---
name: svg-gc
description: Scan and govern the image2ppt SVG asset library for duplicates, invalid assets, missing metadata, and quality drift. Use for repository cleanup and quality maintenance.
---

# SVG GC

Scan `assets/svg/composite/` and report:

- Missing manifest.
- Missing validation report.
- Failed validation.
- Duplicate asset keys.
- Missing preview or license files.

GC reports should recommend repair, merge, revalidate, or removal. Do not delete
assets automatically.
