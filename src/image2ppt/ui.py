from __future__ import annotations

import argparse
import json
from pathlib import Path

from image2ppt.config import PipelineSettings, RepairPolicy, parse_slide_size
from image2ppt.runtime import PipelineRunner
from image2ppt.types import (
    FitMode,
    PresentationSpec,
    SvgAssetBrief,
    SvgAssetSpec,
    SvgManifest,
    SvgPatchOperation,
    SvgValidationReport,
)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = settings_from_args(args)
    runner = PipelineRunner(settings)

    if args.command == "image2":
        spec = runner.image2(Path(args.input), Path(args.spec))
        print(spec.model_dump_json(indent=2))
        return 0
    if args.command == "pptx":
        runner.pptx(Path(args.spec), Path(args.output))
        print(json.dumps({"pptx": args.output}, indent=2))
        return 0
    if args.command == "screenshot":
        screenshots = runner.screenshot(Path(args.pptx), Path(args.out_dir))
        print(json.dumps({"screenshots": [str(path) for path in screenshots]}, indent=2))
        return 0
    if args.command == "diff":
        metrics = runner.compare(Path(args.reference), Path(args.candidate), Path(args.out_dir))
        print(metrics.model_dump_json(indent=2))
        return 0
    if args.command in {"run", "repair"}:
        result = runner.run(Path(args.input), Path(args.out_dir if args.command == "run" else args.work_dir))
        print(
            json.dumps(
                {
                    "out_dir": str(result.out_dir),
                    "spec": str(result.spec_path),
                    "pptx": str(result.pptx_path),
                    "screenshots": [str(path) for path in result.screenshot_paths],
                    "metrics": result.metrics.model_dump(mode="json"),
                    "repair_log": str(result.repair_log_path),
                },
                indent=2,
            )
        )
        return 0
    if args.command == "svg":
        return handle_svg_command(args, runner)
    if args.command == "schema":
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        schema_model = schema_model_for_kind(args.kind)
        output.write_text(json.dumps(schema_model.model_json_schema(), indent=2), encoding="utf-8")
        print(json.dumps({"schema": str(output)}, indent=2))
        return 0
    parser.error(f"unknown command: {args.command}")
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="image2ppt")
    subparsers = parser.add_subparsers(dest="command", required=True)

    image2 = subparsers.add_parser("image2", help="convert an image into SlideSpec JSON")
    image2.add_argument("--input", required=True)
    image2.add_argument("--spec", required=True)
    add_common_settings(image2)

    pptx = subparsers.add_parser("pptx", help="convert SlideSpec JSON into PPTX")
    pptx.add_argument("--spec", required=True)
    pptx.add_argument("--output", required=True)
    add_common_settings(pptx)

    screenshot = subparsers.add_parser("screenshot", help="render deterministic screenshots from PPTX")
    screenshot.add_argument("--pptx", required=True)
    screenshot.add_argument("--out-dir", required=True)
    add_common_settings(screenshot)

    diff = subparsers.add_parser("diff", help="diff a reference image and candidate screenshot")
    diff.add_argument("--reference", required=True)
    diff.add_argument("--candidate", required=True)
    diff.add_argument("--out-dir", required=True)
    add_common_settings(diff)

    run = subparsers.add_parser("run", help="run the full image2ppt pipeline")
    run.add_argument("--input", required=True)
    run.add_argument("--out-dir", required=True)
    add_common_settings(run)

    repair = subparsers.add_parser("repair", help="run the pipeline with repair loop")
    repair.add_argument("--input", required=True)
    repair.add_argument("--work-dir", required=True)
    add_common_settings(repair)

    svg = subparsers.add_parser("svg", help="manage SVG assets")
    svg_subparsers = svg.add_subparsers(dest="svg_command", required=True)

    svg_create = svg_subparsers.add_parser("create", help="create an SVG asset from a brief")
    svg_create.add_argument("--brief", required=True)
    svg_create.add_argument("--assets-root", default="assets/svg")
    add_common_settings(svg_create)

    svg_validate = svg_subparsers.add_parser("validate", help="validate one SVG asset")
    svg_validate.add_argument("--asset-dir", required=True)
    add_common_settings(svg_validate)

    svg_preview = svg_subparsers.add_parser("preview", help="regenerate preview.png for one SVG asset")
    svg_preview.add_argument("--asset-dir", required=True)
    add_common_settings(svg_preview)

    svg_index = svg_subparsers.add_parser("index", help="write an SVG asset search index")
    svg_index.add_argument("--assets-root", default="assets/svg")
    svg_index.add_argument("--output", default="assets/svg/index.json")
    add_common_settings(svg_index)

    svg_gc = svg_subparsers.add_parser("gc", help="scan the SVG asset library for governance issues")
    svg_gc.add_argument("--assets-root", default="assets/svg")
    svg_gc.add_argument("--output", default="assets/svg/gc-report.json")
    add_common_settings(svg_gc)

    svg_qa = svg_subparsers.add_parser("qa", help="run PPTX insertion and screenshot QA for one SVG asset")
    svg_qa.add_argument("--asset-dir", required=True)
    svg_qa.add_argument("--work-dir", required=True)
    add_common_settings(svg_qa)

    schema = subparsers.add_parser("schema", help="write the SlideSpec JSON schema")
    schema.add_argument("--output", required=True)
    schema.add_argument(
        "--kind",
        choices=["slidespec", "svg-brief", "svg-spec", "svg-manifest", "svg-validation-report", "svg-patch"],
        default="slidespec",
    )
    add_common_settings(schema)

    return parser


def add_common_settings(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--target-size", default=None, help="slide size as WIDTHxHEIGHT")
    parser.add_argument("--fit", choices=[mode.value for mode in FitMode], default=FitMode.STRETCH.value)
    parser.add_argument("--diff-threshold", type=float, default=None)
    parser.add_argument("--max-repair-iterations", type=int, default=None)


def settings_from_args(args: argparse.Namespace) -> PipelineSettings:
    target_size = parse_slide_size(getattr(args, "target_size", None))
    repair_kwargs = {}
    if getattr(args, "diff_threshold", None) is not None:
        repair_kwargs["diff_threshold"] = args.diff_threshold
    if getattr(args, "max_repair_iterations", None) is not None:
        repair_kwargs["max_iterations"] = args.max_repair_iterations
    return PipelineSettings(
        target_size=target_size,
        fit=FitMode(getattr(args, "fit", FitMode.STRETCH.value)),
        repair=RepairPolicy(**repair_kwargs),
    )


def handle_svg_command(args: argparse.Namespace, runner: PipelineRunner) -> int:
    if args.svg_command == "create":
        asset_dir = runner.svg_create(Path(args.brief), Path(args.assets_root))
        print(json.dumps({"asset_dir": str(asset_dir)}, indent=2))
        return 0
    if args.svg_command == "validate":
        report = runner.svg_validate(Path(args.asset_dir))
        print(report.model_dump_json(indent=2, by_alias=True))
        return 0 if report.pass_ else 1
    if args.svg_command == "preview":
        preview = runner.svg_preview(Path(args.asset_dir))
        print(json.dumps({"preview": str(preview)}, indent=2))
        return 0
    if args.svg_command == "index":
        entries = runner.svg_index(Path(args.assets_root), Path(args.output))
        print(json.dumps({"output": args.output, "assets": len(entries)}, indent=2))
        return 0
    if args.svg_command == "gc":
        report = runner.svg_gc(Path(args.assets_root), Path(args.output))
        print(json.dumps(report, indent=2))
        return 0 if report["pass"] else 1
    if args.svg_command == "qa":
        metrics = runner.svg_qa(Path(args.asset_dir), Path(args.work_dir))
        print(metrics.model_dump_json(indent=2))
        return 0 if metrics.passed else 1
    raise ValueError(f"unknown svg command: {args.svg_command}")


def schema_model_for_kind(kind: str):
    return {
        "slidespec": PresentationSpec,
        "svg-brief": SvgAssetBrief,
        "svg-spec": SvgAssetSpec,
        "svg-manifest": SvgManifest,
        "svg-validation-report": SvgValidationReport,
        "svg-patch": SvgPatchOperation,
    }[kind]
