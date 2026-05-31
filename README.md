# image2ppt

`image2ppt` is an agent-legible toolchain for converting an input image into a
PowerPoint deck through a typed intermediate representation and a local visual
feedback loop.

```text
image2 -> SlideSpec -> PPTX -> screenshot-diff -> repair
```

The repository is structured around the OpenAI harness-engineering guidance:
short agent map, repo-local docs as source of truth, mechanical boundaries, and
an executable validation loop.

## Quick Start

Run the full local harness:

```powershell
python scripts/run_harness.py
```

Run the CLI on your own image:

```powershell
$env:PYTHONPATH = "src"
python -m image2ppt run --input path\to\input.png --out-dir build\run
```

Important outputs:

- `final.slidespec.json`: validated intermediate representation
- `deck.pptx`: generated PowerPoint package
- `screenshots/slide-001.png`: deterministic screenshot from the PPTX package
- `diff/diff.png`: pixel-diff heatmap
- `repair-log.json`: repair decisions and metrics

## SVG Assets

Create a governed SVG asset from a JSON brief:

```powershell
$env:PYTHONPATH = "src"
python -m image2ppt svg create --brief brief.json --assets-root assets\svg
```

Run SVG asset QA through PPTX insertion and screenshot diff:

```powershell
python -m image2ppt svg qa --asset-dir assets\svg\composite\project\tech_route_closed_loop\v1 --work-dir build\svg-qa
```

SVG assets are inserted into PPTX as a single native SVG object. The local
harness uses `preview.png` for deterministic screenshot validation.

## Commands

```powershell
python -m image2ppt image2 --input input.png --spec build\initial.slidespec.json
python -m image2ppt pptx --spec build\initial.slidespec.json --output build\deck.pptx
python -m image2ppt screenshot --pptx build\deck.pptx --out-dir build\screenshots
python -m image2ppt diff --reference input.png --candidate build\screenshots\slide-001.png --out-dir build\diff
python -m image2ppt repair --input input.png --work-dir build\repair
python -m image2ppt schema --output docs\generated\slidespec.schema.json
python -m image2ppt schema --kind svg-manifest --output docs\generated\svg_manifest.schema.json
```

## Local Development

```powershell
python scripts/check_architecture.py
python -m unittest discover -s tests
```

No network access is required for the default harness.
