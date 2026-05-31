---
name: svg-validate
description: Validate whether clean.svg can enter the image2ppt SVG asset library. Use for SVG security checks, quality gates, and validation_report.json creation.
---

# SVG Validate

Do not subjectively approve assets. Use the CLI/tooling to emit
`validation_report.json`.

Blocking checks:

- Missing required asset files.
- Missing `viewBox`.
- `script`, `foreignObject`, external links, external CSS, remote resources.
- Large base64 payloads.
- Excessive SVG size or path count.
- Unreadable `preview.png`.

Only assets with `validation_report.pass=true` may be referenced by SlideSpec.
