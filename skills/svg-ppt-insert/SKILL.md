---
name: svg-ppt-insert
description: Insert a governed SVG asset into image2ppt SlideSpec/PPTX as one complete native SVG object. Use when a PPT slide needs a composite SVG diagram.
---

# SVG PPT Insert

Use `CompositeSvgElement`.

Rules:

- `type` is `compositeSvg`.
- `insert_mode` is always `single_svg_object`.
- `svg_source` points to `clean.svg`.
- `preview_source` points to `preview.png`.
- Do not decompose the SVG into PPT-native shapes.

Modify the asset through `source.svg` or `asset_spec.json`, not inside PPT.
