from __future__ import annotations

import json
import shutil
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from typing import Any

from PIL import Image

from image2ppt.types import (
    Background,
    Bounds,
    CompositeSvgElement,
    FitMode,
    ImageElement,
    PresentationSpec,
    RectElement,
    Slide,
    SlideElement,
    SlideSize,
    TextElement,
)

EMU_PER_PX = 9525
PML_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
AML_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


@dataclass(frozen=True)
class AssetMapEntry:
    slide_id: str
    element_id: str
    element_type: str
    original_source: str
    pptx_path: str
    asset_key: str | None = None
    preview_source: str | None = None
    preview_pptx_path: str | None = None


def read_spec(path: Path) -> PresentationSpec:
    return PresentationSpec.model_validate_json(path.read_text(encoding="utf-8"))


def write_spec(path: Path, spec: PresentationSpec) -> None:
    ensure_parent(path)
    path.write_text(spec.model_dump_json(indent=2), encoding="utf-8")


def write_json(path: Path, payload: Any) -> None:
    ensure_parent(path)
    if hasattr(payload, "model_dump"):
        payload = payload.model_dump(mode="json", by_alias=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def prepare_asset(input_image: Path, asset_dir: Path, name: str = "source") -> Path:
    asset_dir.mkdir(parents=True, exist_ok=True)
    suffix = input_image.suffix.lower() or ".png"
    target = asset_dir / f"{name}{suffix}"
    if input_image.resolve() != target.resolve():
        shutil.copy2(input_image, target)
    return target


def resolve_asset_path(source: str, base_dir: Path | None) -> Path:
    path = Path(source)
    if path.is_absolute():
        return path
    if base_dir is None:
        return path
    return base_dir / path


class PptxRepository:
    def write_pptx(self, spec: PresentationSpec, output_path: Path, spec_base_dir: Path) -> None:
        ensure_parent(output_path)
        asset_entries: list[AssetMapEntry] = []
        media_payloads: dict[str, bytes] = {}
        slide_xml: list[tuple[str, str, str]] = []
        media_index = 1

        for slide_number, slide in enumerate(spec.slides, start=1):
            rels: list[str] = [
                relationship("rId1", "../slideLayouts/slideLayout1.xml", rel_type("slideLayout"))
            ]
            body, entries, media_index = self._slide_body(
                spec.slide_size,
                slide,
                spec_base_dir,
                slide_number,
                media_index,
                rels,
                media_payloads,
            )
            asset_entries.extend(entries)
            slide_xml.append(
                (
                    f"ppt/slides/slide{slide_number}.xml",
                    self._slide_xml(slide, body),
                    relationships_xml(rels),
                )
            )

        now = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as pptx:
            pptx.writestr("[Content_Types].xml", content_types_xml(spec, media_payloads))
            pptx.writestr("_rels/.rels", root_rels_xml())
            pptx.writestr("docProps/core.xml", core_xml(now))
            pptx.writestr("docProps/app.xml", app_xml(len(spec.slides)))
            pptx.writestr("ppt/presentation.xml", presentation_xml(spec.slide_size, len(spec.slides)))
            pptx.writestr(
                "ppt/_rels/presentation.xml.rels",
                presentation_rels_xml(len(spec.slides)),
            )
            pptx.writestr("ppt/theme/theme1.xml", theme_xml())
            pptx.writestr("ppt/slideMasters/slideMaster1.xml", slide_master_xml())
            pptx.writestr(
                "ppt/slideMasters/_rels/slideMaster1.xml.rels",
                slide_master_rels_xml(),
            )
            pptx.writestr("ppt/slideLayouts/slideLayout1.xml", slide_layout_xml())
            pptx.writestr(
                "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
                slide_layout_rels_xml(),
            )
            for slide_path, xml, rel_xml in slide_xml:
                pptx.writestr(slide_path, xml)
                rel_path = f"ppt/slides/_rels/{Path(slide_path).name}.rels"
                pptx.writestr(rel_path, rel_xml)
            for media_path, payload in media_payloads.items():
                pptx.writestr(media_path, payload)
            pptx.writestr("ppt/customData/slidespec.json", spec.model_dump_json(indent=2))
            pptx.writestr(
                "ppt/customData/asset-map.json",
                json.dumps([entry.__dict__ for entry in asset_entries], indent=2),
            )

    def read_embedded_spec(self, pptx_path: Path) -> PresentationSpec:
        with zipfile.ZipFile(pptx_path) as pptx:
            payload = pptx.read("ppt/customData/slidespec.json").decode("utf-8")
        return PresentationSpec.model_validate_json(payload)

    def extract_render_spec(self, pptx_path: Path, work_dir: Path) -> PresentationSpec:
        work_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(pptx_path) as pptx:
            spec = PresentationSpec.model_validate_json(
                pptx.read("ppt/customData/slidespec.json").decode("utf-8")
            )
            asset_map = json.loads(pptx.read("ppt/customData/asset-map.json").decode("utf-8"))
            replacements: dict[str, str | tuple[str, str]] = {}
            for entry in asset_map:
                pptx_path_value = entry["pptx_path"]
                if not pptx_path_value.startswith("ppt/media/"):
                    raise ValueError(f"unexpected media path in PPTX: {pptx_path_value}")
                target = work_dir / Path(pptx_path_value).name
                target.write_bytes(pptx.read(pptx_path_value))
                if entry.get("element_type") == "compositeSvg":
                    preview_path_value = entry.get("preview_pptx_path")
                    if not preview_path_value or not preview_path_value.startswith("ppt/media/"):
                        raise ValueError(f"unexpected SVG preview path in PPTX: {preview_path_value}")
                    preview_target = work_dir / Path(preview_path_value).name
                    preview_target.write_bytes(pptx.read(preview_path_value))
                    replacements[entry["element_id"]] = (str(target), str(preview_target))
                else:
                    replacements[entry["element_id"]] = str(target)

        data = spec.model_dump(mode="json")
        for slide in data["slides"]:
            for element in slide["elements"]:
                replacement = replacements.get(element["id"])
                if replacement is None:
                    continue
                if element["type"] == "image" and isinstance(replacement, str):
                    element["source"] = replacement
                elif element["type"] == "compositeSvg" and isinstance(replacement, tuple):
                    element["svg_source"] = replacement[0]
                    element["preview_source"] = replacement[1]
        return PresentationSpec.model_validate(data)

    def _slide_body(
        self,
        slide_size: SlideSize,
        slide: Slide,
        spec_base_dir: Path,
        slide_number: int,
        media_index: int,
        rels: list[str],
        media_payloads: dict[str, bytes],
    ) -> tuple[str, list[AssetMapEntry], int]:
        entries: list[AssetMapEntry] = []
        shapes: list[str] = []
        shape_id = 2
        for element in slide.elements:
            if isinstance(element, ImageElement):
                source_path = resolve_asset_path(element.source, spec_base_dir)
                ext = image_extension(source_path)
                media_path = f"ppt/media/image{media_index}{ext}"
                media_payloads[media_path] = source_path.read_bytes()
                rel_id = f"rId{len(rels) + 1}"
                rels.append(relationship(rel_id, f"../media/{Path(media_path).name}", rel_type("image")))
                shapes.append(
                    picture_xml(
                        shape_id,
                        element,
                        rel_id,
                        source_path,
                        slide_size,
                    )
                )
                entries.append(
                    AssetMapEntry(
                        slide_id=slide.id,
                        element_id=element.id,
                        element_type=element.type,
                        original_source=element.source,
                        pptx_path=media_path,
                    )
                )
                media_index += 1
                shape_id += 1
            elif isinstance(element, CompositeSvgElement):
                svg_path = resolve_asset_path(element.svg_source, spec_base_dir)
                preview_path = resolve_asset_path(element.preview_source, spec_base_dir)
                svg_media_path = f"ppt/media/image{media_index}.svg"
                media_payloads[svg_media_path] = svg_path.read_bytes()
                media_index += 1
                preview_ext = image_extension(preview_path)
                preview_media_path = f"ppt/media/image{media_index}{preview_ext}"
                media_payloads[preview_media_path] = preview_path.read_bytes()
                media_index += 1
                rel_id = f"rId{len(rels) + 1}"
                rels.append(relationship(rel_id, f"../media/{Path(svg_media_path).name}", rel_type("image")))
                shapes.append(svg_picture_xml(shape_id, element, rel_id, svg_path))
                entries.append(
                    AssetMapEntry(
                        slide_id=slide.id,
                        element_id=element.id,
                        element_type=element.type,
                        original_source=element.svg_source,
                        pptx_path=svg_media_path,
                        asset_key=element.asset_key,
                        preview_source=element.preview_source,
                        preview_pptx_path=preview_media_path,
                    )
                )
                shape_id += 1
            elif isinstance(element, RectElement):
                shapes.append(rect_xml(shape_id, element))
                shape_id += 1
            elif isinstance(element, TextElement):
                shapes.append(text_xml(shape_id, element))
                shape_id += 1
            else:
                raise TypeError(f"unsupported element: {element!r}")
        return "\n".join(shapes), entries, media_index

    def _slide_xml(self, slide: Slide, body: str) -> str:
        return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="{AML_NS}" xmlns:r="{R_NS}" xmlns:p="{PML_NS}">
  <p:cSld>
    {background_xml(slide.background)}
    <p:spTree>
      <p:nvGrpSpPr>
        <p:cNvPr id="1" name=""/>
        <p:cNvGrpSpPr/>
        <p:nvPr/>
      </p:nvGrpSpPr>
      <p:grpSpPr>
        <a:xfrm>
          <a:off x="0" y="0"/>
          <a:ext cx="0" cy="0"/>
          <a:chOff x="0" y="0"/>
          <a:chExt cx="0" cy="0"/>
        </a:xfrm>
      </p:grpSpPr>
      {body}
    </p:spTree>
  </p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sld>"""


def image_extension(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".gif", ".svg"}:
        return ".jpg" if suffix == ".jpeg" else suffix
    return ".png"


def px_to_emu(value: float) -> int:
    return int(round(value * EMU_PER_PX))


def attr(value: Any) -> str:
    return escape(str(value), quote=True)


def strip_color(value: str) -> str:
    return value.replace("#", "").upper()


def rel_type(name: str) -> str:
    return f"http://schemas.openxmlformats.org/officeDocument/2006/relationships/{name}"


def relationship(rel_id: str, target: str, rel_type_value: str) -> str:
    return f'<Relationship Id="{attr(rel_id)}" Type="{attr(rel_type_value)}" Target="{attr(target)}"/>'


def relationships_xml(items: list[str]) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="{REL_NS}">
  {chr(10).join(items)}
</Relationships>"""


def background_xml(background: Background) -> str:
    color = strip_color(background.color)
    return f"""<p:bg>
      <p:bgPr>
        <a:solidFill><a:srgbClr val="{color}"/></a:solidFill>
        <a:effectLst/>
      </p:bgPr>
    </p:bg>"""


def picture_xml(
    shape_id: int,
    element: ImageElement,
    rel_id: str,
    source_path: Path,
    slide_size: SlideSize,
) -> str:
    bounds, crop = fitted_bounds_and_crop(element.bbox, source_path, element.fit)
    src_rect = ""
    if crop:
        src_rect = (
            f'<a:srcRect l="{crop["l"]}" t="{crop["t"]}" '
            f'r="{crop["r"]}" b="{crop["b"]}"/>'
        )
    return f"""<p:pic>
        <p:nvPicPr>
          <p:cNvPr id="{shape_id}" name="{attr(element.id)}"/>
          <p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr>
          <p:nvPr/>
        </p:nvPicPr>
        <p:blipFill>
          <a:blip r:embed="{attr(rel_id)}"/>
          {src_rect}
          <a:stretch><a:fillRect/></a:stretch>
        </p:blipFill>
        {shape_properties_xml(bounds)}
      </p:pic>"""


def svg_picture_xml(
    shape_id: int,
    element: CompositeSvgElement,
    rel_id: str,
    svg_path: Path,
) -> str:
    bounds = fitted_svg_bounds(element.bbox, svg_path) if element.preserve_aspect_ratio else element.bbox
    return f"""<p:pic>
        <p:nvPicPr>
          <p:cNvPr id="{shape_id}" name="{attr(element.id)}"/>
          <p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr>
          <p:nvPr/>
        </p:nvPicPr>
        <p:blipFill>
          <a:blip r:embed="{attr(rel_id)}"/>
          <a:stretch><a:fillRect/></a:stretch>
        </p:blipFill>
        {shape_properties_xml(bounds)}
      </p:pic>"""


def rect_xml(shape_id: int, element: RectElement) -> str:
    fill = strip_color(element.fill)
    line = '<a:ln><a:noFill/></a:ln>'
    if element.stroke and element.stroke_width > 0:
        line = (
            f'<a:ln w="{px_to_emu(element.stroke_width)}">'
            f'<a:solidFill><a:srgbClr val="{strip_color(element.stroke)}"/></a:solidFill>'
            "</a:ln>"
        )
    alpha = int(round(element.opacity * 100000))
    return f"""<p:sp>
        <p:nvSpPr>
          <p:cNvPr id="{shape_id}" name="{attr(element.id)}"/>
          <p:cNvSpPr/>
          <p:nvPr/>
        </p:nvSpPr>
        <p:spPr>
          <a:xfrm>
            <a:off x="{px_to_emu(element.bbox.x)}" y="{px_to_emu(element.bbox.y)}"/>
            <a:ext cx="{px_to_emu(element.bbox.width)}" cy="{px_to_emu(element.bbox.height)}"/>
          </a:xfrm>
          <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
          <a:solidFill><a:srgbClr val="{fill}"><a:alpha val="{alpha}"/></a:srgbClr></a:solidFill>
          {line}
        </p:spPr>
        <p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody>
      </p:sp>"""


def text_xml(shape_id: int, element: TextElement) -> str:
    color = strip_color(element.color)
    align = {"left": "l", "center": "ctr", "right": "r"}[element.align.value]
    bold = ' b="1"' if element.bold else ""
    return f"""<p:sp>
        <p:nvSpPr>
          <p:cNvPr id="{shape_id}" name="{attr(element.id)}"/>
          <p:cNvSpPr txBox="1"/>
          <p:nvPr/>
        </p:nvSpPr>
        <p:spPr>
          <a:xfrm>
            <a:off x="{px_to_emu(element.bbox.x)}" y="{px_to_emu(element.bbox.y)}"/>
            <a:ext cx="{px_to_emu(element.bbox.width)}" cy="{px_to_emu(element.bbox.height)}"/>
          </a:xfrm>
          <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
          <a:noFill/>
          <a:ln><a:noFill/></a:ln>
        </p:spPr>
        <p:txBody>
          <a:bodyPr wrap="square"/>
          <a:lstStyle/>
          <a:p>
            <a:pPr algn="{align}"/>
            <a:r>
              <a:rPr lang="en-US" sz="{int(round(element.font_size * 100))}"{bold}>
                <a:solidFill><a:srgbClr val="{color}"/></a:solidFill>
                <a:latin typeface="{attr(element.font_family)}"/>
              </a:rPr>
              <a:t>{escape(element.text)}</a:t>
            </a:r>
          </a:p>
        </p:txBody>
      </p:sp>"""


def shape_properties_xml(bounds: Bounds) -> str:
    return f"""<p:spPr>
          <a:xfrm>
            <a:off x="{px_to_emu(bounds.x)}" y="{px_to_emu(bounds.y)}"/>
            <a:ext cx="{px_to_emu(bounds.width)}" cy="{px_to_emu(bounds.height)}"/>
          </a:xfrm>
          <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
        </p:spPr>"""


def fitted_bounds_and_crop(
    bounds: Bounds,
    source_path: Path,
    fit: FitMode,
) -> tuple[Bounds, dict[str, int] | None]:
    if fit == FitMode.STRETCH:
        return bounds, None
    with Image.open(source_path) as image:
        image_w, image_h = image.size
    image_ratio = image_w / image_h
    box_ratio = bounds.width / bounds.height
    if fit == FitMode.CONTAIN:
        if image_ratio > box_ratio:
            width = bounds.width
            height = width / image_ratio
        else:
            height = bounds.height
            width = height * image_ratio
        return (
            Bounds(
                x=bounds.x + (bounds.width - width) / 2,
                y=bounds.y + (bounds.height - height) / 2,
                width=width,
                height=height,
            ),
            None,
        )
    if image_ratio > box_ratio:
        visible_w = image_h * box_ratio
        crop_each = (image_w - visible_w) / 2 / image_w
        crop = {"l": round(crop_each * 100000), "r": round(crop_each * 100000), "t": 0, "b": 0}
    else:
        visible_h = image_w / box_ratio
        crop_each = (image_h - visible_h) / 2 / image_h
        crop = {"l": 0, "r": 0, "t": round(crop_each * 100000), "b": round(crop_each * 100000)}
    return bounds, crop


def fitted_svg_bounds(bounds: Bounds, svg_path: Path) -> Bounds:
    svg_size = read_svg_view_box_size(svg_path)
    if svg_size is None:
        return bounds
    svg_w, svg_h = svg_size
    image_ratio = svg_w / svg_h
    box_ratio = bounds.width / bounds.height
    if image_ratio > box_ratio:
        width = bounds.width
        height = width / image_ratio
    else:
        height = bounds.height
        width = height * image_ratio
    return Bounds(
        x=bounds.x + (bounds.width - width) / 2,
        y=bounds.y + (bounds.height - height) / 2,
        width=width,
        height=height,
    )


def read_svg_view_box_size(svg_path: Path) -> tuple[float, float] | None:
    try:
        root = ET.parse(svg_path).getroot()
    except ET.ParseError:
        return None
    view_box = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    if not view_box:
        return None
    parts = view_box.replace(",", " ").split()
    if len(parts) != 4:
        return None
    try:
        width = float(parts[2])
        height = float(parts[3])
    except ValueError:
        return None
    if width <= 0 or height <= 0:
        return None
    return width, height


def content_types_xml(spec: PresentationSpec, media_payloads: dict[str, bytes]) -> str:
    defaults = {
        "rels": "application/vnd.openxmlformats-package.relationships+xml",
        "xml": "application/xml",
        "json": "application/json",
    }
    for path in media_payloads:
        ext = Path(path).suffix.lower().lstrip(".")
        if ext == "jpg":
            defaults["jpg"] = "image/jpeg"
        elif ext == "png":
            defaults["png"] = "image/png"
        elif ext == "gif":
            defaults["gif"] = "image/gif"
        elif ext == "svg":
            defaults["svg"] = "image/svg+xml"
    default_xml = "\n  ".join(
        f'<Default Extension="{ext}" ContentType="{ctype}"/>' for ext, ctype in sorted(defaults.items())
    )
    slide_overrides = "\n  ".join(
        f'<Override PartName="/ppt/slides/slide{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(1, len(spec.slides) + 1)
    )
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  {default_xml}
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>
  <Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>
  <Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
  {slide_overrides}
</Types>"""


def root_rels_xml() -> str:
    return relationships_xml(
        [
            relationship("rId1", "ppt/presentation.xml", rel_type("officeDocument")),
            relationship(
                "rId2",
                "docProps/core.xml",
                "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties",
            ),
            relationship("rId3", "docProps/app.xml", rel_type("extended-properties")),
        ]
    )


def core_xml(created_at: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
  xmlns:dc="http://purl.org/dc/elements/1.1/"
  xmlns:dcterms="http://purl.org/dc/terms/"
  xmlns:dcmitype="http://purl.org/dc/dcmitype/"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>image2ppt generated deck</dc:title>
  <dc:creator>image2ppt</dc:creator>
  <cp:lastModifiedBy>image2ppt</cp:lastModifiedBy>
  <dcterms:created xsi:type="dcterms:W3CDTF">{created_at}</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">{created_at}</dcterms:modified>
</cp:coreProperties>"""


def app_xml(slide_count: int) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
  xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Application>image2ppt</Application>
  <PresentationFormat>On-screen Show</PresentationFormat>
  <Slides>{slide_count}</Slides>
  <Notes>0</Notes>
  <HiddenSlides>0</HiddenSlides>
  <MMClips>0</MMClips>
  <ScaleCrop>false</ScaleCrop>
  <Company>OpenAI Codex local workspace</Company>
  <LinksUpToDate>false</LinksUpToDate>
  <SharedDoc>false</SharedDoc>
  <HyperlinksChanged>false</HyperlinksChanged>
  <AppVersion>16.0000</AppVersion>
</Properties>"""


def presentation_xml(slide_size: SlideSize, slide_count: int) -> str:
    slide_ids = "\n    ".join(
        f'<p:sldId id="{255 + i}" r:id="rId{1 + i}"/>' for i in range(1, slide_count + 1)
    )
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="{AML_NS}" xmlns:r="{R_NS}" xmlns:p="{PML_NS}">
  <p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>
  <p:sldIdLst>
    {slide_ids}
  </p:sldIdLst>
  <p:sldSz cx="{px_to_emu(slide_size.width)}" cy="{px_to_emu(slide_size.height)}" type="custom"/>
  <p:notesSz cx="6858000" cy="9144000"/>
  <p:defaultTextStyle/>
</p:presentation>"""


def presentation_rels_xml(slide_count: int) -> str:
    items = [relationship("rId1", "slideMasters/slideMaster1.xml", rel_type("slideMaster"))]
    for i in range(1, slide_count + 1):
        items.append(relationship(f"rId{1 + i}", f"slides/slide{i}.xml", rel_type("slide")))
    return relationships_xml(items)


def slide_master_xml() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="{AML_NS}" xmlns:r="{R_NS}" xmlns:p="{PML_NS}">
  <p:cSld><p:spTree>
    <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
    <p:grpSpPr/>
  </p:spTree></p:cSld>
  <p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2"
    accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6"
    hlink="hlink" folHlink="folHlink"/>
  <p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
  <p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles>
</p:sldMaster>"""


def slide_master_rels_xml() -> str:
    return relationships_xml(
        [
            relationship("rId1", "../slideLayouts/slideLayout1.xml", rel_type("slideLayout")),
            relationship("rId2", "../theme/theme1.xml", rel_type("theme")),
        ]
    )


def slide_layout_xml() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="{AML_NS}" xmlns:r="{R_NS}" xmlns:p="{PML_NS}" type="blank" preserve="1">
  <p:cSld name="Blank"><p:spTree>
    <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
    <p:grpSpPr/>
  </p:spTree></p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sldLayout>"""


def slide_layout_rels_xml() -> str:
    return relationships_xml([relationship("rId1", "../slideMasters/slideMaster1.xml", rel_type("slideMaster"))])


def theme_xml() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="{AML_NS}" name="image2ppt">
  <a:themeElements>
    <a:clrScheme name="image2ppt">
      <a:dk1><a:srgbClr val="111111"/></a:dk1>
      <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
      <a:dk2><a:srgbClr val="1F2937"/></a:dk2>
      <a:lt2><a:srgbClr val="F8FAFC"/></a:lt2>
      <a:accent1><a:srgbClr val="2563EB"/></a:accent1>
      <a:accent2><a:srgbClr val="059669"/></a:accent2>
      <a:accent3><a:srgbClr val="DC2626"/></a:accent3>
      <a:accent4><a:srgbClr val="F59E0B"/></a:accent4>
      <a:accent5><a:srgbClr val="7C3AED"/></a:accent5>
      <a:accent6><a:srgbClr val="0891B2"/></a:accent6>
      <a:hlink><a:srgbClr val="2563EB"/></a:hlink>
      <a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="image2ppt">
      <a:majorFont><a:latin typeface="Arial"/></a:majorFont>
      <a:minorFont><a:latin typeface="Arial"/></a:minorFont>
    </a:fontScheme>
    <a:fmtScheme name="image2ppt">
      <a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>
      <a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>
      <a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>
      <a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>
    </a:fmtScheme>
  </a:themeElements>
  <a:objectDefaults/>
  <a:extraClrSchemeLst/>
</a:theme>"""
