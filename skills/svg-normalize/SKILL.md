---
name: svg-normalize
description: Clean source.svg into clean.svg for an image2ppt SVG asset. Use before validation, preview rendering, PPT insertion, or asset indexing.
---

# SVG Normalize

Run the repository SVG normalize workflow rather than hand-editing final SVG.

Output `clean.svg`:

- Fixed `viewBox`.
- No width or height attributes.
- No `script`, `foreignObject`, external references, external CSS, or remote fonts.
- Inline, deterministic styling.

Keep `source.svg` editable; `clean.svg` is the PPT delivery asset.
