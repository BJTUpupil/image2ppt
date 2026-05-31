# SVG Asset Harness

## Principle

SVG assets are managed through repository-embedded skills, but skills are not
the only source of truth. Each skill must produce or consume structured files
that tools can validate.

```text
skills -> schemas -> tools -> manifest -> preview -> validation -> screenshot QA
```

## Asset Directory

```text
assets/svg/composite/<domain>/<slug>/<version>/
  source.svg
  clean.svg
  preview.png
  asset_brief.json
  asset_spec.json
  manifest.json
  validation_report.json
  license.json
  CHANGELOG.md
```

`source.svg` is editable. `clean.svg` is the native SVG inserted into PPTX.
`preview.png` is the deterministic local rendering used by the harness.

## SlideSpec Integration

Use `CompositeSvgElement`:

```json
{
  "id": "main-composite-svg",
  "type": "compositeSvg",
  "asset_key": "project.tech_route_closed_loop.v1",
  "svg_source": "assets/svg/composite/project/tech_route_closed_loop/v1/clean.svg",
  "preview_source": "assets/svg/composite/project/tech_route_closed_loop/v1/preview.png",
  "bbox": { "x": 0, "y": 0, "width": 1600, "height": 900 },
  "preserve_aspect_ratio": true,
  "insert_mode": "single_svg_object"
}
```

PPTX generation treats this as one object. Do not decompose it into PPT-native
rectangles, text, or arrows.

## Quality Gates

`clean.svg` must have:

- A single `<svg>` root and fixed `viewBox`.
- No `script`, `foreignObject`, external resources, remote fonts, external CSS,
  or large base64 payloads.
- Reasonable size and path count.
- A readable `preview.png`.

`validation_report.pass=true` is required before assets are referenced in
production SlideSpec files.

## Skills

The repository keeps one skill per lifecycle step under `skills/svg-*`.
Each skill is an instruction boundary; the CLI and tests provide the mechanical
boundary.
