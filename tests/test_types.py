from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from image2ppt.types import (
    Background,
    Bounds,
    CompositeSvgElement,
    ImageElement,
    PresentationSpec,
    Slide,
    SlideSize,
    SvgAssetBrief,
    SvgAssetSpec,
    SvgManifest,
    SvgPatchOperation,
    SvgValidationReport,
)


class TypesTest(unittest.TestCase):
    def test_validates_color(self) -> None:
        background = Background(color="ffffff")
        self.assertEqual(background.color, "#FFFFFF")

    def test_rejects_duplicate_element_ids(self) -> None:
        element = ImageElement(
            id="dup",
            source="image.png",
            bbox=Bounds(x=0, y=0, width=100, height=100),
        )
        with self.assertRaises(ValueError):
            Slide(id="slide", elements=[element, element])

    def test_generates_json_schema(self) -> None:
        schema = PresentationSpec.model_json_schema()
        self.assertIn("$defs", schema)
        self.assertIn("slides", schema["properties"])

    def test_generates_svg_json_schemas(self) -> None:
        for model in [SvgAssetBrief, SvgAssetSpec, SvgManifest, SvgValidationReport, SvgPatchOperation]:
            schema = model.model_json_schema()
            self.assertIn("properties", schema)

    def test_builds_minimal_spec(self) -> None:
        spec = PresentationSpec(
            slide_size=SlideSize(width=100, height=100),
            slides=[
                Slide(
                    id="slide-001",
                    elements=[
                        ImageElement(
                            id="image-001",
                            source="image.png",
                            bbox=Bounds(x=0, y=0, width=100, height=100),
                        )
                    ],
                )
            ],
        )
        self.assertEqual(spec.version, "image2ppt.spec.v1")

    def test_builds_composite_svg_element(self) -> None:
        element = CompositeSvgElement(
            id="main-svg",
            asset_key="project.tech_route_closed_loop.v1",
            svg_source="clean.svg",
            preview_source="preview.png",
            bbox=Bounds(x=0, y=0, width=1600, height=900),
        )
        self.assertEqual(element.insert_mode, "single_svg_object")

    def test_validates_svg_asset_key(self) -> None:
        SvgAssetBrief(asset_key="project.tech_route_closed_loop.v1", title="Route")
        with self.assertRaises(ValueError):
            SvgAssetBrief(asset_key="Project.Route.V1", title="Route")


if __name__ == "__main__":
    unittest.main()
