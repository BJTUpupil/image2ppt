---
name: svg-index
description: Build or refresh the image2ppt SVG asset search index from manifests. Use after creating, validating, repairing, or deleting SVG assets.
---

# SVG Index

Use `manifest.json` plus asset metadata. Do not index only filenames.

Index entries must include:

- `asset_key`, title, asset directory.
- `clean.svg` and `preview.png` paths.
- tags and validation status.

Refresh the index after asset creation or repair.
