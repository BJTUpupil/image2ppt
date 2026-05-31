from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from image2ppt.config import PipelineSettings, RepairPolicy, parse_slide_size
from image2ppt.runtime import PipelineRunner
from image2ppt.types import FitMode


class PipelineTest(unittest.TestCase):
    def test_full_pipeline_repairs_contain_to_stretch(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            image_path = root / "input.png"
            make_fixture(image_path, size=(800, 600))
            settings = PipelineSettings(
                target_size=parse_slide_size("1280x720"),
                fit=FitMode.CONTAIN,
                repair=RepairPolicy(max_iterations=2, diff_threshold=3.0),
            )
            result = PipelineRunner(settings).run(image_path, root / "run")
            self.assertTrue(result.metrics.passed)
            self.assertTrue(result.pptx_path.exists())
            self.assertTrue(result.screenshot_paths[0].exists())
            self.assertTrue(result.repair_log_path.exists())

    def test_pptx_embeds_spec_and_asset_map(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            image_path = root / "input.png"
            make_fixture(image_path)
            runner = PipelineRunner()
            spec_path = root / "spec.slidespec.json"
            pptx_path = root / "deck.pptx"
            runner.image2(image_path, spec_path)
            runner.pptx(spec_path, pptx_path)
            with zipfile.ZipFile(pptx_path) as pptx:
                names = set(pptx.namelist())
            self.assertIn("ppt/customData/slidespec.json", names)
            self.assertIn("ppt/customData/asset-map.json", names)
            self.assertIn("ppt/slides/slide1.xml", names)


def make_fixture(path: Path, size: tuple[int, int] = (640, 360)) -> None:
    image = Image.new("RGB", size, "#F8FAFC")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, size[0] - 1, size[1] - 1), outline="#111827", width=4)
    draw.rectangle((32, 32, size[0] - 32, size[1] // 3), fill="#2563EB")
    draw.rectangle((32, size[1] // 2, size[0] // 2, size[1] - 32), fill="#059669")
    image.save(path)


if __name__ == "__main__":
    unittest.main()
