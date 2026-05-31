from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from image2ppt.config import PipelineSettings
from image2ppt.repo import read_json, resolve_asset_path, write_json
from image2ppt.types import (
    Background,
    Bounds,
    CompositeSvgElement,
    DiffMetrics,
    FitMode,
    ImageElement,
    PresentationSpec,
    RectElement,
    RepairAction,
    Slide,
    SlideSize,
    SvgAssetBrief,
    SvgAssetIndexEntry,
    SvgAssetSpec,
    SvgLicense,
    SvgManifest,
    SvgQualityGrade,
    SvgValidationIssue,
    SvgValidationReport,
    SourceImageMetadata,
    TextAlign,
    TextElement,
)

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
MAX_EXCELLENT_SVG_BYTES = 300_000
MAX_ALLOWED_SVG_BYTES = 1_000_000
MAX_EXCELLENT_PATHS = 500
MAX_ALLOWED_PATHS = 1500
ASSET_REQUIRED_FILES = [
    "source.svg",
    "clean.svg",
    "preview.png",
    "asset_brief.json",
    "asset_spec.json",
    "manifest.json",
    "validation_report.json",
    "license.json",
    "CHANGELOG.md",
]

ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)


class ImageAnalyzer:
    def analyze(self, image_path: Path) -> SourceImageMetadata:
        with Image.open(image_path) as image:
            rgb = image.convert("RGB")
            width, height = rgb.size
            sample = rgb.resize((1, 1))
            average = sample.getpixel((0, 0))
            pixels = np.asarray(rgb.resize((64, 64)), dtype=np.uint8).reshape(-1, 3)
            median = tuple(int(value) for value in np.median(pixels, axis=0))
        return SourceImageMetadata(
            path=str(image_path),
            width=width,
            height=height,
            average_color=rgb_to_hex(average),
            median_color=rgb_to_hex(median),
        )


class ImageToSpecService:
    def __init__(self, analyzer: ImageAnalyzer | None = None) -> None:
        self._analyzer = analyzer or ImageAnalyzer()

    def build_spec(
        self,
        image_path: Path,
        asset_reference: str,
        settings: PipelineSettings,
    ) -> PresentationSpec:
        metadata = self._analyzer.analyze(image_path)
        slide_size = settings.target_size or SlideSize(width=metadata.width, height=metadata.height)
        element = ImageElement(
            id="image-001",
            source=asset_reference,
            fit=settings.fit,
            bbox=Bounds(x=0, y=0, width=slide_size.width, height=slide_size.height),
        )
        slide = Slide(
            id="slide-001",
            background=Background(color=metadata.median_color),
            elements=[element],
        )
        return PresentationSpec(
            slide_size=slide_size,
            slides=[slide],
            metadata={"source_image": metadata.model_dump(mode="json")},
        )


class SlideRenderer:
    def render(self, spec: PresentationSpec, out_dir: Path, base_dir: Path | None = None) -> list[Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        rendered: list[Path] = []
        for index, slide in enumerate(spec.slides, start=1):
            output = out_dir / f"slide-{index:03d}.png"
            self.render_slide(spec.slide_size, slide, output, base_dir=base_dir)
            rendered.append(output)
        return rendered

    def render_slide(
        self,
        slide_size: SlideSize,
        slide: Slide,
        output_path: Path,
        base_dir: Path | None = None,
    ) -> None:
        canvas = Image.new("RGBA", (slide_size.width, slide_size.height), parse_color(slide.background.color) + (255,))
        for element in slide.elements:
            if isinstance(element, ImageElement):
                self._draw_image(canvas, element, base_dir)
            elif isinstance(element, CompositeSvgElement):
                self._draw_composite_svg(canvas, element, base_dir)
            elif isinstance(element, RectElement):
                self._draw_rect(canvas, element)
            elif isinstance(element, TextElement):
                self._draw_text(canvas, element)
            else:
                raise TypeError(f"unsupported element: {element!r}")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.convert("RGB").save(output_path)

    def _draw_image(self, canvas: Image.Image, element: ImageElement, base_dir: Path | None) -> None:
        source = resolve_asset_path(element.source, base_dir)
        with Image.open(source) as image:
            rgba = image.convert("RGBA")
        fitted = fit_image(rgba, element.bbox, element.fit)
        if element.opacity < 1.0:
            alpha = fitted.getchannel("A").point(lambda value: int(value * element.opacity))
            fitted.putalpha(alpha)
        x = round(element.bbox.x)
        y = round(element.bbox.y)
        canvas.alpha_composite(fitted, (x, y))

    def _draw_composite_svg(
        self,
        canvas: Image.Image,
        element: CompositeSvgElement,
        base_dir: Path | None,
    ) -> None:
        source = resolve_asset_path(element.preview_source, base_dir)
        with Image.open(source) as image:
            rgba = image.convert("RGBA")
        fit = FitMode.CONTAIN if element.preserve_aspect_ratio else FitMode.STRETCH
        fitted = fit_image(rgba, element.bbox, fit)
        if element.opacity < 1.0:
            alpha = fitted.getchannel("A").point(lambda value: int(value * element.opacity))
            fitted.putalpha(alpha)
        canvas.alpha_composite(fitted, (round(element.bbox.x), round(element.bbox.y)))

    def _draw_rect(self, canvas: Image.Image, element: RectElement) -> None:
        overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        box = bounds_tuple(element.bbox)
        fill = parse_color(element.fill) + (round(255 * element.opacity),)
        outline = parse_color(element.stroke) + (255,) if element.stroke else None
        radius = round(element.radius)
        if radius > 0:
            draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=round(element.stroke_width))
        else:
            draw.rectangle(box, fill=fill, outline=outline, width=round(element.stroke_width))
        canvas.alpha_composite(overlay)

    def _draw_text(self, canvas: Image.Image, element: TextElement) -> None:
        draw = ImageDraw.Draw(canvas)
        font = load_font(element.font_size, element.bold)
        box = bounds_tuple(element.bbox)
        color = parse_color(element.color) + (round(255 * element.opacity),)
        text_bbox = draw.multiline_textbbox((0, 0), element.text, font=font)
        text_width = text_bbox[2] - text_bbox[0]
        if element.align == TextAlign.CENTER:
            x = box[0] + max(0, (box[2] - box[0] - text_width) / 2)
            align = "center"
        elif element.align == TextAlign.RIGHT:
            x = box[2] - text_width
            align = "right"
        else:
            x = box[0]
            align = "left"
        draw.multiline_text((x, box[1]), element.text, font=font, fill=color, align=align)


class ScreenshotDiffService:
    def compare(
        self,
        reference_path: Path,
        candidate_path: Path,
        out_dir: Path,
        threshold: float,
    ) -> DiffMetrics:
        out_dir.mkdir(parents=True, exist_ok=True)
        with Image.open(candidate_path) as candidate_image:
            candidate = candidate_image.convert("RGB")
        with Image.open(reference_path) as reference_image:
            reference = reference_image.convert("RGB").resize(candidate.size, resample=resampling_lanczos())

        ref_array = np.asarray(reference, dtype=np.int16)
        cand_array = np.asarray(candidate, dtype=np.int16)
        diff = np.abs(ref_array - cand_array)
        heat = np.max(diff, axis=2).astype(np.uint8)
        diff_image = Image.merge(
            "RGB",
            (
                Image.fromarray(heat, "L"),
                Image.new("L", candidate.size, 0),
                Image.fromarray(255 - heat, "L"),
            ),
        )
        diff_path = out_dir / "diff.png"
        diff_image.save(diff_path)

        changed = np.any(diff > 0, axis=2)
        mae = float(np.mean(diff))
        rmse = float(math.sqrt(np.mean(np.square(diff.astype(np.float64)))))
        p95 = float(np.percentile(diff, 95))
        max_error = int(np.max(diff))
        metrics = DiffMetrics(
            reference=str(reference_path),
            candidate=str(candidate_path),
            diff_image=str(diff_path),
            reference_size=SlideSize(width=reference.size[0], height=reference.size[1]),
            candidate_size=SlideSize(width=candidate.size[0], height=candidate.size[1]),
            mean_abs_error=mae,
            root_mean_square_error=rmse,
            p95_abs_error=p95,
            max_abs_error=max_error,
            changed_pixel_ratio=float(np.mean(changed)),
            threshold=threshold,
            passed=mae <= threshold,
        )
        return metrics


class RepairService:
    def __init__(self, analyzer: ImageAnalyzer | None = None) -> None:
        self._analyzer = analyzer or ImageAnalyzer()

    def repair(
        self,
        spec: PresentationSpec,
        reference_image: Path,
        iteration: int,
        metrics: DiffMetrics,
    ) -> tuple[PresentationSpec, list[RepairAction]]:
        if metrics.passed:
            return spec, []

        data = spec.model_dump(mode="json")
        metadata = self._analyzer.analyze(reference_image)
        actions: list[RepairAction] = []
        for slide in data["slides"]:
            if slide["background"]["color"] != metadata.median_color:
                slide["background"]["color"] = metadata.median_color
                actions.append(
                    RepairAction(
                        iteration=iteration,
                        action="set-background",
                        target=slide["id"],
                        detail=f"sampled median color {metadata.median_color}",
                    )
                )
            for element in slide["elements"]:
                if element["type"] != "image":
                    continue
                if is_full_slide(element["bbox"], spec.slide_size) and element.get("fit") != FitMode.STRETCH:
                    element["fit"] = FitMode.STRETCH
                    actions.append(
                        RepairAction(
                            iteration=iteration,
                            action="set-image-fit",
                            target=element["id"],
                            detail="full-slide image switched to stretch for pixel fidelity",
                        )
                    )
        if not actions:
            actions.append(
                RepairAction(
                    iteration=iteration,
                    action="no-op",
                    target="presentation",
                    detail="no deterministic repair rule matched the current diff",
                )
            )
        return PresentationSpec.model_validate(data), actions


class SvgAssetService:
    def create_asset(self, brief: SvgAssetBrief, assets_root: Path) -> Path:
        asset_dir = asset_dir_for_key(assets_root, brief.asset_key)
        asset_dir.mkdir(parents=True, exist_ok=True)
        spec = SvgAssetSpec(
            asset_key=brief.asset_key,
            title=brief.title,
            view_box=brief.view_box,
            layout_type=brief.layout_type,
            content={"description": brief.description, "scenario": brief.scenario},
            style=brief.style,
        )
        license_info = SvgLicense(asset_key=brief.asset_key)
        write_json(asset_dir / "asset_brief.json", brief)
        write_json(asset_dir / "asset_spec.json", spec)
        write_json(asset_dir / "license.json", license_info)
        (asset_dir / "source.svg").write_text(generate_template_svg(spec), encoding="utf-8")
        self.normalize_asset(asset_dir)
        self.preview_asset(asset_dir)
        changelog = asset_dir / "CHANGELOG.md"
        if not changelog.exists():
            changelog.write_text("# Changelog\n\n- v1: Created by image2ppt SVG harness.\n", encoding="utf-8")
        write_json(
            asset_dir / "manifest.json",
            SvgManifest(
                asset_key=spec.asset_key,
                title=spec.title,
                domain=brief.domain,
                scenario=brief.scenario,
                layout_type=spec.layout_type,
                tags=brief.tags,
                style=spec.style,
                view_box=spec.view_box,
                text_mode=spec.text_mode,
                version=spec.asset_key.split(".")[-1],
                license=license_info.license,
                validation_passed=False,
            ),
        )
        report = self.validate_asset(asset_dir)
        manifest = manifest_from_asset(asset_dir, brief, spec, license_info, report)
        write_json(asset_dir / "manifest.json", manifest)
        return asset_dir

    def normalize_asset(self, asset_dir: Path) -> Path:
        source_path = asset_dir / "source.svg"
        clean_path = asset_dir / "clean.svg"
        spec = SvgAssetSpec.model_validate(read_json(asset_dir / "asset_spec.json"))
        root = parse_svg(source_path)
        remove_unsafe_svg_nodes(root)
        root.attrib["viewBox"] = spec.view_box
        root.attrib.pop("width", None)
        root.attrib.pop("height", None)
        root.attrib.setdefault("role", "img")
        root.attrib.setdefault("aria-label", spec.title)
        clean_path.write_text(svg_to_text(root), encoding="utf-8")
        return clean_path

    def preview_asset(self, asset_dir: Path, scale: int = 1) -> Path:
        spec = SvgAssetSpec.model_validate(read_json(asset_dir / "asset_spec.json"))
        width = spec.width * scale
        height = spec.height * scale
        preview_path = asset_dir / ("preview.png" if scale == 1 else f"preview@{scale}x.png")
        draw_template_preview(spec, preview_path, width, height)
        return preview_path

    def validate_asset(self, asset_dir: Path) -> SvgValidationReport:
        asset_key = read_asset_key(asset_dir)
        issues: list[SvgValidationIssue] = []
        warnings: list[SvgValidationIssue] = []
        for required in ASSET_REQUIRED_FILES:
            if required == "validation_report.json":
                continue
            if not (asset_dir / required).exists():
                issues.append(blocking("missing-file", f"missing required asset file: {required}"))

        clean_path = asset_dir / "clean.svg"
        if clean_path.exists():
            validate_clean_svg(clean_path, issues, warnings)
        preview_path = asset_dir / "preview.png"
        if preview_path.exists():
            validate_preview(preview_path, issues, warnings)
        score = max(0.0, 1.0 - len(issues) * 0.25 - len(warnings) * 0.05)
        grade = quality_grade(score, bool(issues))
        report = SvgValidationReport(
            asset_key=asset_key,
            pass_=not issues,
            score=score,
            grade=grade,
            blocking_issues=issues,
            warnings=warnings,
            fix_suggestions=[suggest_fix(issue) for issue in issues],
        )
        write_json(asset_dir / "validation_report.json", report)
        update_manifest_validation(asset_dir, report)
        return report

    def index_assets(self, assets_root: Path, output_path: Path) -> list[SvgAssetIndexEntry]:
        entries: list[SvgAssetIndexEntry] = []
        for manifest_path in sorted(assets_root.glob("composite/*/*/*/manifest.json")):
            asset_dir = manifest_path.parent
            manifest = SvgManifest.model_validate(read_json(manifest_path))
            entries.append(
                SvgAssetIndexEntry(
                    asset_key=manifest.asset_key,
                    title=manifest.title,
                    asset_dir=str(asset_dir),
                    clean_file=str(asset_dir / manifest.clean_file),
                    preview_file=str(asset_dir / manifest.preview_file),
                    tags=manifest.tags,
                    validation_passed=manifest.validation_passed,
                )
            )
        write_json(output_path, {"assets": [entry.model_dump(mode="json") for entry in entries]})
        return entries

    def gc_assets(self, assets_root: Path, output_path: Path) -> dict[str, object]:
        missing_manifest: list[str] = []
        invalid_assets: list[str] = []
        duplicate_keys: list[str] = []
        seen: set[str] = set()
        for asset_dir in sorted(assets_root.glob("composite/*/*/*")):
            if not asset_dir.is_dir():
                continue
            manifest_path = asset_dir / "manifest.json"
            if not manifest_path.exists():
                missing_manifest.append(str(asset_dir))
                continue
            manifest = SvgManifest.model_validate(read_json(manifest_path))
            if manifest.asset_key in seen:
                duplicate_keys.append(manifest.asset_key)
            seen.add(manifest.asset_key)
            report_path = asset_dir / "validation_report.json"
            if not report_path.exists():
                invalid_assets.append(manifest.asset_key)
                continue
            report = SvgValidationReport.model_validate(read_json(report_path))
            if not report.pass_:
                invalid_assets.append(manifest.asset_key)
        payload = {
            "pass": not missing_manifest and not invalid_assets and not duplicate_keys,
            "missing_manifest": missing_manifest,
            "invalid_assets": invalid_assets,
            "duplicate_keys": duplicate_keys,
        }
        write_json(output_path, payload)
        return payload


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def parse_color(value: str | None) -> tuple[int, int, int]:
    if value is None:
        return (0, 0, 0)
    text = value[1:] if value.startswith("#") else value
    return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))


def bounds_tuple(bounds: Bounds) -> tuple[int, int, int, int]:
    return (
        round(bounds.x),
        round(bounds.y),
        round(bounds.x + bounds.width),
        round(bounds.y + bounds.height),
    )


def fit_image(image: Image.Image, bounds: Bounds, fit: FitMode) -> Image.Image:
    target = (round(bounds.width), round(bounds.height))
    if fit == FitMode.STRETCH:
        return image.resize(target, resample=resampling_lanczos())
    if fit == FitMode.CONTAIN:
        contained = Image.new("RGBA", target, (0, 0, 0, 0))
        resized = image.copy()
        resized.thumbnail(target, resample=resampling_lanczos())
        x = (target[0] - resized.width) // 2
        y = (target[1] - resized.height) // 2
        contained.alpha_composite(resized, (x, y))
        return contained
    return cover_image(image, target)


def cover_image(image: Image.Image, target: tuple[int, int]) -> Image.Image:
    image_ratio = image.width / image.height
    target_ratio = target[0] / target[1]
    if image_ratio > target_ratio:
        new_height = target[1]
        new_width = round(new_height * image_ratio)
    else:
        new_width = target[0]
        new_height = round(new_width / image_ratio)
    resized = image.resize((new_width, new_height), resample=resampling_lanczos())
    left = max(0, (new_width - target[0]) // 2)
    top = max(0, (new_height - target[1]) // 2)
    return resized.crop((left, top, left + target[0], top + target[1]))


def load_font(size: float, bold: bool) -> ImageFont.ImageFont:
    candidates = ["arialbd.ttf" if bold else "arial.ttf", "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, round(size))
        except OSError:
            continue
    return ImageFont.load_default()


def resampling_lanczos() -> int:
    return getattr(Image, "Resampling", Image).LANCZOS


def is_full_slide(bbox: dict[str, float], slide_size: SlideSize) -> bool:
    return (
        abs(bbox["x"]) <= 1
        and abs(bbox["y"]) <= 1
        and abs(bbox["width"] - slide_size.width) <= 1
        and abs(bbox["height"] - slide_size.height) <= 1
    )


def asset_dir_for_key(assets_root: Path, asset_key: str) -> Path:
    parts = asset_key.split(".")
    domain = parts[0]
    version = parts[-1]
    slug = "_".join(parts[1:-1])
    return assets_root / "composite" / domain / slug / version


def read_asset_key(asset_dir: Path) -> str:
    for name in ("asset_spec.json", "manifest.json", "asset_brief.json"):
        path = asset_dir / name
        if path.exists():
            payload = read_json(path)
            if "asset_key" in payload:
                return str(payload["asset_key"])
    return "unknown.unknown.unknown.v1"


def generate_template_svg(spec: SvgAssetSpec) -> str:
    title = escape_xml(spec.title)
    subtitle = escape_xml(str(spec.content.get("description", ""))[:120])
    return f'''<svg xmlns="{SVG_NS}" viewBox="{spec.view_box}" role="img" aria-label="{title}">
  <rect x="0" y="0" width="{spec.width}" height="{spec.height}" fill="#F8FAFC"/>
  <rect x="72" y="72" width="{spec.width - 144}" height="108" rx="28" fill="#2563EB"/>
  <text x="{spec.width / 2}" y="140" text-anchor="middle" font-family="Arial, sans-serif" font-size="44" font-weight="700" fill="#FFFFFF">{title}</text>
  <g id="layer-modules" fill="none" stroke="#111827" stroke-width="4">
    <rect x="112" y="288" width="312" height="184" rx="24" fill="#FFFFFF"/>
    <rect x="644" y="288" width="312" height="184" rx="24" fill="#FFFFFF"/>
    <rect x="1176" y="288" width="312" height="184" rx="24" fill="#FFFFFF"/>
    <path d="M424 380 L644 380"/>
    <path d="M956 380 L1176 380"/>
    <polygon points="634,362 666,380 634,398" fill="#111827" stroke="none"/>
    <polygon points="1166,362 1198,380 1166,398" fill="#111827" stroke="none"/>
  </g>
  <g id="layer-labels" font-family="Arial, sans-serif" font-size="32" fill="#111827" text-anchor="middle">
    <text x="268" y="392">Brief</text>
    <text x="800" y="392">SVG Asset</text>
    <text x="1332" y="392">PPTX</text>
    <text x="{spec.width / 2}" y="590" font-size="28" fill="#475569">{subtitle}</text>
  </g>
</svg>
'''


def draw_template_preview(spec: SvgAssetSpec, output_path: Path, width: int, height: int) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    scale_x = width / spec.width
    scale_y = height / spec.height
    image = Image.new("RGB", (width, height), "#F8FAFC")
    draw = ImageDraw.Draw(image)
    font_title = load_font(44 * scale_y, True)
    font_label = load_font(32 * scale_y, False)
    font_subtitle = load_font(28 * scale_y, False)
    draw.rounded_rectangle(scaled_box((72, 72, spec.width - 72, 180), scale_x, scale_y), radius=round(28 * scale_y), fill="#2563EB")
    draw_centered(draw, (spec.width / 2 * scale_x, 140 * scale_y), spec.title, font_title, "#FFFFFF")
    modules = [(112, 288, 424, 472, "Brief"), (644, 288, 956, 472, "SVG Asset"), (1176, 288, 1488, 472, "PPTX")]
    for x1, y1, x2, y2, label in modules:
        draw.rounded_rectangle(scaled_box((x1, y1, x2, y2), scale_x, scale_y), radius=round(24 * scale_y), fill="#FFFFFF", outline="#111827", width=max(1, round(4 * scale_y)))
        draw_centered(draw, ((x1 + x2) / 2 * scale_x, 392 * scale_y), label, font_label, "#111827")
    draw.line((424 * scale_x, 380 * scale_y, 644 * scale_x, 380 * scale_y), fill="#111827", width=max(1, round(4 * scale_y)))
    draw.line((956 * scale_x, 380 * scale_y, 1176 * scale_x, 380 * scale_y), fill="#111827", width=max(1, round(4 * scale_y)))
    draw.polygon(scale_points([(634, 362), (666, 380), (634, 398)], scale_x, scale_y), fill="#111827")
    draw.polygon(scale_points([(1166, 362), (1198, 380), (1166, 398)], scale_x, scale_y), fill="#111827")
    subtitle = str(spec.content.get("description", ""))[:120]
    draw_centered(draw, (spec.width / 2 * scale_x, 590 * scale_y), subtitle, font_subtitle, "#475569")
    image.save(output_path)


def parse_svg(path: Path) -> ET.Element:
    return ET.parse(path).getroot()


def remove_unsafe_svg_nodes(root: ET.Element) -> None:
    for parent in list(root.iter()):
        for child in list(parent):
            tag = local_name(child.tag)
            if tag in {"script", "foreignObject", "link"}:
                parent.remove(child)
                continue
            remove_external_references(child)
    remove_external_references(root)


def remove_external_references(node: ET.Element) -> None:
    for key in list(node.attrib):
        lname = local_name(key)
        value = node.attrib[key].strip()
        if lname in {"href", "src"} and is_external_reference(value):
            del node.attrib[key]
        if lname == "style" and has_external_style(value):
            del node.attrib[key]


def validate_clean_svg(path: Path, issues: list[SvgValidationIssue], warnings: list[SvgValidationIssue]) -> None:
    size = path.stat().st_size
    if size > MAX_ALLOWED_SVG_BYTES:
        issues.append(blocking("svg-too-large", "clean.svg is larger than 1MB"))
    elif size > MAX_EXCELLENT_SVG_BYTES:
        warnings.append(warning("svg-large", "clean.svg is larger than 300KB"))
    try:
        root = parse_svg(path)
    except ET.ParseError as exc:
        issues.append(blocking("invalid-xml", f"clean.svg is not valid XML: {exc}"))
        return
    if local_name(root.tag) != "svg":
        issues.append(blocking("not-svg-root", "clean.svg must have one svg root"))
    if not (root.attrib.get("viewBox") or root.attrib.get("viewbox")):
        issues.append(blocking("missing-viewbox", "clean.svg must define viewBox"))
    path_count = 0
    for node in root.iter():
        tag = local_name(node.tag)
        if tag == "path":
            path_count += 1
        if tag in {"script", "foreignObject"}:
            issues.append(blocking(f"unsafe-{tag.lower()}", f"clean.svg contains <{tag}>"))
        for key, value in node.attrib.items():
            lname = local_name(key)
            if lname in {"href", "src"} and is_external_reference(value):
                issues.append(blocking("external-reference", f"clean.svg contains external reference: {value}"))
            if "base64" in value and len(value) > 4096:
                issues.append(blocking("large-base64", "clean.svg contains a large base64 payload"))
            if lname == "style" and has_external_style(value):
                issues.append(blocking("external-style", "clean.svg contains external CSS or URL style"))
    if path_count > MAX_ALLOWED_PATHS:
        issues.append(blocking("too-many-paths", "clean.svg has more than 1500 paths"))
    elif path_count > MAX_EXCELLENT_PATHS:
        warnings.append(warning("many-paths", "clean.svg has more than 500 paths"))


def validate_preview(path: Path, issues: list[SvgValidationIssue], warnings: list[SvgValidationIssue]) -> None:
    try:
        with Image.open(path) as image:
            width, height = image.size
    except OSError as exc:
        issues.append(blocking("invalid-preview", f"preview.png is not readable: {exc}"))
        return
    if width <= 0 or height <= 0:
        issues.append(blocking("invalid-preview-size", "preview.png has invalid dimensions"))
    if width < 600 or height < 300:
        warnings.append(warning("small-preview", "preview.png is small for visual QA"))


def manifest_from_asset(
    asset_dir: Path,
    brief: SvgAssetBrief,
    spec: SvgAssetSpec,
    license_info: SvgLicense,
    report: SvgValidationReport,
) -> SvgManifest:
    return SvgManifest(
        asset_key=spec.asset_key,
        title=spec.title,
        domain=brief.domain,
        scenario=brief.scenario,
        layout_type=spec.layout_type,
        tags=brief.tags,
        style=spec.style,
        view_box=spec.view_box,
        text_mode=spec.text_mode,
        version=spec.asset_key.split(".")[-1],
        license=license_info.license,
        validation_passed=report.pass_,
    )


def update_manifest_validation(asset_dir: Path, report: SvgValidationReport) -> None:
    manifest_path = asset_dir / "manifest.json"
    if not manifest_path.exists():
        return
    data = read_json(manifest_path)
    data["validation_passed"] = report.pass_
    write_json(manifest_path, data)


def blocking(code: str, message: str) -> SvgValidationIssue:
    return SvgValidationIssue(code=code, message=message, severity="blocking")


def warning(code: str, message: str) -> SvgValidationIssue:
    return SvgValidationIssue(code=code, message=message, severity="warning")


def suggest_fix(issue: SvgValidationIssue) -> str:
    suggestions = {
        "missing-file": "regenerate the asset directory with svg create",
        "missing-viewbox": "run svg normalize to set a fixed viewBox",
        "external-reference": "inline or remove external resources",
        "unsafe-script": "remove script elements from source.svg",
        "unsafe-foreignobject": "replace foreignObject content with SVG primitives",
    }
    return suggestions.get(issue.code, f"fix {issue.code}")


def quality_grade(score: float, has_blocking: bool) -> SvgQualityGrade:
    if has_blocking:
        return SvgQualityGrade.D
    if score >= 0.9:
        return SvgQualityGrade.A
    if score >= 0.75:
        return SvgQualityGrade.B
    return SvgQualityGrade.C


def local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def is_external_reference(value: str) -> bool:
    stripped = value.strip().lower()
    return stripped.startswith(("http://", "https://", "//", "file:"))


def has_external_style(value: str) -> bool:
    return bool(re.search(r"url\(\s*['\"]?(https?:|//|file:)", value, flags=re.IGNORECASE))


def svg_to_text(root: ET.Element) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def escape_xml(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def scaled_box(box: tuple[float, float, float, float], sx: float, sy: float) -> tuple[int, int, int, int]:
    return tuple(round(value * (sx if index % 2 == 0 else sy)) for index, value in enumerate(box))  # type: ignore[return-value]


def scale_points(points: list[tuple[float, float]], sx: float, sy: float) -> list[tuple[int, int]]:
    return [(round(x * sx), round(y * sy)) for x, y in points]


def draw_centered(
    draw: ImageDraw.ImageDraw,
    center: tuple[float, float],
    text: str,
    font: ImageFont.ImageFont,
    fill: str,
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    draw.text((center[0] - width / 2, center[1] - height / 2), text, fill=fill, font=font)
