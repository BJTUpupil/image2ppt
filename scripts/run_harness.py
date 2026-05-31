from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the local image2ppt harness.")
    parser.add_argument("--input", default=None, help="Optional input image. A sample is generated when omitted.")
    parser.add_argument("--out-dir", default=str(ROOT / "build" / "harness"))
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    input_image = Path(args.input) if args.input else out_dir / "sample-input.png"
    if args.input is None:
        make_sample_image(input_image)
    svg_brief = out_dir / "svg-brief.json"
    make_svg_brief(svg_brief)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)

    commands = [
        [sys.executable, "scripts/check_architecture.py"],
        [
            sys.executable,
            "-m",
            "image2ppt",
            "run",
            "--input",
            str(input_image),
            "--out-dir",
            str(out_dir / "run"),
            "--target-size",
            "1280x720",
            "--fit",
            "contain",
            "--diff-threshold",
            "3.0",
            "--max-repair-iterations",
            "2",
        ],
        [
            sys.executable,
            "-m",
            "image2ppt",
            "svg",
            "create",
            "--brief",
            str(svg_brief),
            "--assets-root",
            str(out_dir / "assets" / "svg"),
        ],
        [
            sys.executable,
            "-m",
            "image2ppt",
            "svg",
            "qa",
            "--asset-dir",
            str(out_dir / "assets" / "svg" / "composite" / "project" / "tech_route_closed_loop" / "v1"),
            "--work-dir",
            str(out_dir / "svg-qa"),
        ],
        [
            sys.executable,
            "-m",
            "image2ppt",
            "svg",
            "index",
            "--assets-root",
            str(out_dir / "assets" / "svg"),
            "--output",
            str(out_dir / "assets" / "svg" / "index.json"),
        ],
        [
            sys.executable,
            "-m",
            "image2ppt",
            "svg",
            "gc",
            "--assets-root",
            str(out_dir / "assets" / "svg"),
            "--output",
            str(out_dir / "assets" / "svg" / "gc-report.json"),
        ],
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
    ]
    for command in commands:
        print(f"+ {' '.join(command)}", flush=True)
        completed = subprocess.run(command, cwd=ROOT, env=env, text=True)
        if completed.returncode != 0:
            return completed.returncode
    print(f"harness artifacts: {out_dir / 'run'}")
    return 0


def make_sample_image(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (960, 540), "#F8FAFC")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 959, 539), outline="#111827", width=8)
    draw.rectangle((80, 78, 880, 180), fill="#2563EB")
    draw.rectangle((80, 225, 515, 460), fill="#059669")
    draw.rectangle((560, 225, 880, 460), fill="#F59E0B")
    draw.text((108, 112), "image2ppt harness", fill="#FFFFFF")
    draw.text((110, 270), "SlideSpec", fill="#FFFFFF")
    draw.text((595, 270), "PPTX", fill="#111827")
    image.save(path)


def make_svg_brief(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "asset_key": "project.tech_route_closed_loop.v1",
        "title": "Project Technical Route Closed Loop",
        "domain": ["project", "proposal"],
        "scenario": ["PPT", "technical route"],
        "layout_type": "closed_loop_route",
        "description": "Skill-first SVG asset governance for image2ppt.",
        "view_box": "0 0 1600 900",
        "style": {"color_mode": "print-safe", "shape": "rounded"},
        "tags": ["technical route", "svg harness", "ppt"],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
