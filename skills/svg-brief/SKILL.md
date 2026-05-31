---
name: svg-brief
description: Convert user intent for a reusable SVG diagram or icon asset into a structured image2ppt SVG asset brief. Use when a request starts or revises an SVG asset before generation.
---

# SVG Brief

Write only `asset_brief.json` content. Do not generate SVG.

Required fields:

- `asset_key`: stable lowercase key such as `project.tech_route_closed_loop.v1`.
- `title`: human-readable asset title.
- `domain`, `scenario`, `layout_type`, `description`, `view_box`, `style`, `tags`.

Keep `view_box` at `0 0 1600 900` for composite PPT diagrams unless the user gives a stronger reason.
Set intended PPT insertion to single SVG object in the description or style notes.
