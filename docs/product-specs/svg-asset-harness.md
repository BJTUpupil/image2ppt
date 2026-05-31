# SVG Asset Harness Product Spec

## Goal

Manage reusable SVG assets for PowerPoint generation with a skill-first,
tool-enforced, repository-recorded workflow.

## Contract

Every governed SVG asset has:

- `source.svg`: editable source.
- `clean.svg`: sanitized SVG inserted into PPTX as one object.
- `preview.png`: deterministic local rendering used for screenshot QA.
- `asset_brief.json`, `asset_spec.json`, `manifest.json`.
- `validation_report.json`, `license.json`, `CHANGELOG.md`.

## Workflow

```text
brief -> retrieve -> generate -> normalize -> preview -> validate -> index -> ppt-insert -> qa -> repair/gc
```

The first implementation is deterministic and local-only. It does not require
CairoSVG, resvg, LibreOffice, PowerPoint, or network access.

## Acceptance Criteria

- `CompositeSvgElement` is part of SlideSpec.
- PPTX output embeds native SVG media and a preview fallback.
- Local screenshot rendering uses the preview image.
- Validation rejects unsafe SVG constructs.
- The harness creates, validates, indexes, GC scans, inserts, and QA checks a
  sample SVG asset.
