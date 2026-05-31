---
name: svg-repair
description: Produce minimal repair patches for governed image2ppt SVG assets based on validation or screenshot QA reports. Use when an SVG asset fails quality gates.
---

# SVG Repair

Repair by minimal patch. Do not rewrite the whole SVG unless the asset is marked
unrecoverable.

Allowed patch intents:

- Set fixed `viewBox`.
- Remove unsafe elements.
- Move a named group.
- Adjust stroke width.
- Replace text by id.

Do not change `asset_key` meaning, introduce a new style, or modify unrelated
regions.
