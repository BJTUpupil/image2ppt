---
name: svg-generate
description: Generate source.svg for an image2ppt governed SVG asset from asset_brief.json or asset_spec.json. Use after retrieval decides a new SVG asset is needed.
---

# SVG Generate

Generate `source.svg` only. Do not validate or normalize.

Priority order:

1. Existing template.
2. Programmatic drawing.
3. DSL-to-SVG.
4. LLM SVG draft.
5. Human-created import.

Hard rules:

- Use a fixed `viewBox`.
- Do not use `script`, `foreignObject`, external CSS, external images, or remote fonts.
- Do not use `marker-end`; draw arrowheads as paths or polygons.
