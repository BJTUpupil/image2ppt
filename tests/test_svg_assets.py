from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from image2ppt.runtime import PipelineRunner
from image2ppt.service import SvgAssetService
from image2ppt.types import SvgAssetBrief, SvgValidationReport


class SvgAssetTest(unittest.TestCase):
    def test_svg_asset_lifecycle_and_pptx_qa(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            brief = SvgAssetBrief(
                asset_key="project.tech_route_closed_loop.v1",
                title="Project Technical Route Closed Loop",
                domain=["project"],
                scenario=["PPT"],
                layout_type="closed_loop_route",
                description="SVG harness lifecycle fixture.",
                tags=["route", "svg"],
            )
            asset_dir = SvgAssetService().create_asset(brief, root / "assets" / "svg")
            for name in [
                "source.svg",
                "clean.svg",
                "preview.png",
                "asset_brief.json",
                "asset_spec.json",
                "manifest.json",
                "validation_report.json",
                "license.json",
                "CHANGELOG.md",
            ]:
                self.assertTrue((asset_dir / name).exists(), name)

            report = SvgValidationReport.model_validate(json.loads((asset_dir / "validation_report.json").read_text()))
            self.assertTrue(report.pass_)

            metrics = PipelineRunner().svg_qa(asset_dir, root / "qa")
            self.assertTrue(metrics.passed)

            with zipfile.ZipFile(root / "qa" / "svg-qa.pptx") as pptx:
                names = set(pptx.namelist())
            self.assertIn("ppt/media/image1.svg", names)
            self.assertIn("ppt/media/image2.png", names)
            self.assertIn("ppt/customData/asset-map.json", names)

    def test_validation_rejects_unsafe_svg(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            asset_dir = SvgAssetService().create_asset(
                SvgAssetBrief(asset_key="project.unsafe_svg.v1", title="Unsafe"),
                root / "assets" / "svg",
            )
            (asset_dir / "clean.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><script>alert(1)</script></svg>',
                encoding="utf-8",
            )
            report = SvgAssetService().validate_asset(asset_dir)
            self.assertFalse(report.pass_)
            self.assertEqual(report.grade, "D")

    def test_index_and_gc(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            assets_root = root / "assets" / "svg"
            SvgAssetService().create_asset(
                SvgAssetBrief(asset_key="project.route_map.v1", title="Route Map"),
                assets_root,
            )
            runner = PipelineRunner()
            entries = runner.svg_index(assets_root, root / "index.json")
            self.assertEqual(len(entries), 1)
            report = runner.svg_gc(assets_root, root / "gc.json")
            self.assertTrue(report["pass"])


if __name__ == "__main__":
    unittest.main()
