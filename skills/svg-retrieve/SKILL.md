---
name: svg-retrieve
description: Search the repository SVG asset library before creating a new asset. Use when selecting, reusing, patching, or versioning an existing image2ppt SVG asset.
---

# SVG Retrieve

Search `assets/svg/index.json` first, then matching `manifest.json` files under
`assets/svg/composite/`.

Decision thresholds:

- `confidence >= 0.85`: reuse or patch existing asset.
- `0.60 <= confidence < 0.85`: derive a new version from the closest asset.
- `confidence < 0.60`: create a new asset.

Return the chosen `asset_key`, asset directory, confidence, and reason.
