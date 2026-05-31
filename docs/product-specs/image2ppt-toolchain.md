# image2ppt Toolchain Product Spec

## Goal

Build a detailed, local-first pipeline that transforms an input image into a
PowerPoint deck and validates the visual result through screenshot diffing.

## Non-Goals

- Full OCR, semantic layout extraction, or LLM-based design reconstruction.
- Dependence on PowerPoint, LibreOffice, or network-installed packages for the
  default validation loop.
- Manual repair steps hidden outside the repository.

## User Workflow

```powershell
python -m image2ppt run --input input.png --out-dir build/run
```

The command should leave a complete audit trail in `build/run`.

## Acceptance Criteria

- The input image is converted to a validated `SlideSpec`.
- A `.pptx` file is generated from the `SlideSpec`.
- The `.pptx` embeds the `SlideSpec` and an asset map for deterministic local
  screenshot rendering.
- The screenshot renderer writes one PNG per slide.
- The diff step writes JSON metrics and a heatmap image.
- The repair step runs a bounded loop and records every action.
- The repository includes mechanical architecture checks and unit tests.

## SlideSpec Scope

The first supported subset is intentionally constrained:

- Presentation size.
- Slide background color.
- Image elements with `stretch`, `contain`, or `cover` fitting.
- Rectangle elements.
- Text elements.

Future extractors can add richer semantics without changing the pipeline
contract.
