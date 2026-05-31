from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from image2ppt.config import PipelineSettings
from image2ppt.repo import PptxRepository, prepare_asset, read_json, read_spec, write_json, write_spec
from image2ppt.service import ImageToSpecService, RepairService, ScreenshotDiffService, SlideRenderer, SvgAssetService
from image2ppt.types import (
    Bounds,
    CompositeSvgElement,
    DiffMetrics,
    PresentationSpec,
    RepairIteration,
    RepairLog,
    Slide,
    SlideSize,
    SvgAssetBrief,
    SvgAssetIndexEntry,
    SvgAssetSpec,
    SvgValidationReport,
)


@dataclass(frozen=True)
class PipelineRunResult:
    out_dir: Path
    spec_path: Path
    pptx_path: Path
    screenshot_paths: list[Path]
    metrics: DiffMetrics
    repair_log_path: Path


class PipelineRunner:
    def __init__(self, settings: PipelineSettings | None = None) -> None:
        self.settings = settings or PipelineSettings()
        self.pptx_repo = PptxRepository()
        self.image_to_spec = ImageToSpecService()
        self.renderer = SlideRenderer()
        self.diff = ScreenshotDiffService()
        self.repair = RepairService()
        self.svg_assets = SvgAssetService()

    def image2(self, input_image: Path, spec_path: Path) -> PresentationSpec:
        asset = prepare_asset(input_image, spec_path.parent / "assets")
        spec = self.image_to_spec.build_spec(
            asset,
            asset_reference=f"assets/{asset.name}",
            settings=self.settings,
        )
        write_spec(spec_path, spec)
        return spec

    def pptx(self, spec_path: Path, output_path: Path) -> None:
        spec = read_spec(spec_path)
        self.pptx_repo.write_pptx(spec, output_path, spec_base_dir=spec_path.parent)

    def screenshot(self, pptx_path: Path, out_dir: Path) -> list[Path]:
        render_assets = out_dir / "_assets"
        spec = self.pptx_repo.extract_render_spec(pptx_path, render_assets)
        return self.renderer.render(spec, out_dir, base_dir=None)

    def compare(self, reference: Path, candidate: Path, out_dir: Path) -> DiffMetrics:
        metrics = self.diff.compare(
            reference,
            candidate,
            out_dir,
            threshold=self.settings.repair.diff_threshold,
        )
        write_json(out_dir / "metrics.json", metrics)
        return metrics

    def run(self, input_image: Path, out_dir: Path) -> PipelineRunResult:
        out_dir.mkdir(parents=True, exist_ok=True)
        asset = prepare_asset(input_image, out_dir / "assets")
        current_spec = self.image_to_spec.build_spec(
            asset,
            asset_reference=f"assets/{asset.name}",
            settings=self.settings,
        )
        write_spec(out_dir / "initial.slidespec.json", current_spec)

        repair_log = RepairLog()
        final_metrics: DiffMetrics | None = None
        for iteration in range(self.settings.repair.max_iterations + 1):
            iteration_dir = out_dir / "iterations" / f"{iteration:02d}"
            iteration_spec = iteration_dir / "slidespec.json"
            iteration_pptx = iteration_dir / "deck.pptx"
            iteration_screenshots = iteration_dir / "screenshots"
            iteration_diff = iteration_dir / "diff"
            write_spec(iteration_spec, current_spec)
            self.pptx_repo.write_pptx(current_spec, iteration_pptx, spec_base_dir=out_dir)
            screenshots = self.screenshot(iteration_pptx, iteration_screenshots)
            metrics = self.compare(input_image, screenshots[0], iteration_diff)
            final_metrics = metrics
            actions = []
            if not metrics.passed and iteration < self.settings.repair.max_iterations:
                repaired, actions = self.repair.repair(current_spec, input_image, iteration, metrics)
                current_spec = repaired
            repair_log.iterations.append(
                RepairIteration(iteration=iteration, metrics=metrics, actions=actions)
            )
            if metrics.passed or not actions:
                break

        if final_metrics is None:
            raise RuntimeError("pipeline did not execute any iterations")

        repair_log.final_passed = final_metrics.passed
        final_spec_path = out_dir / "final.slidespec.json"
        final_pptx_path = out_dir / "deck.pptx"
        final_screenshots_dir = out_dir / "screenshots"
        final_diff_dir = out_dir / "diff"
        write_spec(final_spec_path, current_spec)
        self.pptx_repo.write_pptx(current_spec, final_pptx_path, spec_base_dir=out_dir)
        final_screenshots = self.screenshot(final_pptx_path, final_screenshots_dir)
        final_metrics = self.compare(input_image, final_screenshots[0], final_diff_dir)
        repair_log.final_passed = final_metrics.passed
        repair_log_path = out_dir / "repair-log.json"
        write_json(repair_log_path, repair_log)
        return PipelineRunResult(
            out_dir=out_dir,
            spec_path=final_spec_path,
            pptx_path=final_pptx_path,
            screenshot_paths=final_screenshots,
            metrics=final_metrics,
            repair_log_path=repair_log_path,
        )

    def svg_create(self, brief_path: Path, assets_root: Path) -> Path:
        brief = SvgAssetBrief.model_validate(read_json(brief_path))
        return self.svg_assets.create_asset(brief, assets_root)

    def svg_validate(self, asset_dir: Path) -> SvgValidationReport:
        return self.svg_assets.validate_asset(asset_dir)

    def svg_preview(self, asset_dir: Path) -> Path:
        return self.svg_assets.preview_asset(asset_dir)

    def svg_index(self, assets_root: Path, output_path: Path) -> list[SvgAssetIndexEntry]:
        return self.svg_assets.index_assets(assets_root, output_path)

    def svg_gc(self, assets_root: Path, output_path: Path) -> dict[str, object]:
        return self.svg_assets.gc_assets(assets_root, output_path)

    def svg_qa(self, asset_dir: Path, work_dir: Path) -> DiffMetrics:
        work_dir.mkdir(parents=True, exist_ok=True)
        spec_data = read_json(asset_dir / "asset_spec.json")
        asset_spec = SvgAssetSpec.model_validate(spec_data)
        slide_size = SlideSize(width=asset_spec.width, height=asset_spec.height)
        slide_spec = PresentationSpec(
            slide_size=slide_size,
            slides=[
                Slide(
                    id="slide-001",
                    elements=[
                        CompositeSvgElement(
                            id="main-composite-svg",
                            asset_key=asset_spec.asset_key,
                            svg_source=str((asset_dir / "clean.svg").resolve()),
                            preview_source=str((asset_dir / "preview.png").resolve()),
                            bbox=Bounds(x=0, y=0, width=slide_size.width, height=slide_size.height),
                        )
                    ],
                )
            ],
            metadata={"svg_asset_key": asset_spec.asset_key},
        )
        spec_path = work_dir / "svg-qa.slidespec.json"
        pptx_path = work_dir / "svg-qa.pptx"
        screenshots_dir = work_dir / "screenshots"
        diff_dir = work_dir / "diff"
        write_spec(spec_path, slide_spec)
        self.pptx_repo.write_pptx(slide_spec, pptx_path, spec_base_dir=work_dir)
        screenshots = self.screenshot(pptx_path, screenshots_dir)
        metrics = self.compare(asset_dir / "preview.png", screenshots[0], diff_dir)
        write_json(work_dir / "svg-qa-report.json", metrics)
        return metrics
