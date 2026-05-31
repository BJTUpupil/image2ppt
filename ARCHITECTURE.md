# Architecture

The toolchain is intentionally small, layered, and mechanically checked.
It follows the harness-engineering principle that agents need predictable
structure, local facts, and executable feedback loops.

## Pipeline

```text
image2 -> SlideSpec -> PPTX -> screenshot-diff -> repair
```

- `image2` reads a raster image and emits a validated `SlideSpec`.
- `SlideSpec` is the canonical intermediate representation.
- `compositeSvg` elements reference governed SVG assets as single objects.
- `PPTX` generation writes a PowerPoint package and embeds provenance metadata.
- `screenshot-diff` renders the generated PPTX through a deterministic local
  renderer and compares it with the source image.
- `repair` applies bounded deterministic fixes, regenerates, and repeats.

## Layers

Code under `src/image2ppt/` is divided into fixed layers. A layer may import
from its own layer or lower-numbered layers only.

| Rank | Module | Responsibility |
| --- | --- | --- |
| 0 | `types.py` | Typed schemas, enums, metrics, and validation models |
| 1 | `config.py` | Defaults, thresholds, and settings objects |
| 2 | `repo.py` | File IO, PPTX package IO, embedded metadata, JSON persistence |
| 3 | `service.py` | Pure-ish domain services: image analysis, rendering, diff, repair |
| 4 | `runtime.py` | End-to-end orchestration and command workflows |
| 5 | `ui.py`, `cli.py`, `__main__.py` | CLI parsing and user-facing command dispatch |

The boundary check lives in `scripts/check_architecture.py`.

SVG assets follow the same layers: SVG schemas live in `types.py`, asset IO and
PPTX packaging live in `repo.py`, asset lifecycle services live in `service.py`,
and CLI workflows live in `runtime.py` plus `ui.py`.

## Data Boundary

All external inputs are parsed into Pydantic models at the boundary:

- JSON SlideSpec files are parsed as `PresentationSpec`.
- Pipeline settings are parsed as `PipelineSettings`.
- Diff results are emitted as `DiffMetrics`.

## PPTX Strategy

The repository does not depend on PowerPoint, LibreOffice, or network-installed
packages for its critical path. It writes a constrained, valid OOXML package
directly and embeds the SlideSpec plus an asset map inside the PPTX. The local
screenshot renderer reads that embedded metadata and renders the supported
shape subset with Pillow.

This gives agents a deterministic feedback loop in CI-like environments while
leaving room to add optional renderers later.

## Mechanical Invariants

- `AGENTS.md` stays short and map-like.
- Required docs exist and are linked.
- Layer imports do not point upward.
- The CLI has an end-to-end harness path that creates screenshots and diffs.
- The generated PPTX carries enough metadata for local screenshot rendering.
- SVG assets have manifest, validation report, preview, and license files before
  they can be referenced by `SlideSpec`.
