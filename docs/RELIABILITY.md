# Reliability

## Local Harness Contract

`python scripts/run_harness.py` must run without network access and produce:

- A synthetic input image.
- A SlideSpec JSON file.
- A PPTX package.
- At least one screenshot PNG.
- Diff metrics JSON.
- A repair log.

## Failure Diagnostics

Each pipeline run writes machine-readable artifacts to the output directory.
Agents should inspect these files before changing code:

- `initial.slidespec.json`
- `final.slidespec.json`
- `metrics.json`
- `repair-log.json`
- `screenshots/`
- `diff/`

## Determinism

The default renderer uses Pillow and embedded PPTX metadata so tests do not
depend on the host having a GUI office suite.
