# Security

## Input Handling

- Treat image files and SlideSpec JSON as untrusted inputs.
- Parse JSON into Pydantic models before use.
- Resolve element asset paths relative to the spec file or explicit workdir.
- Do not execute content from PPTX packages.

## File System Scope

CLI commands write only to caller-provided output directories. The harness uses
`build/harness/` by default.

## Network

The default toolchain does not use network access.

## SVG Assets

- Treat `source.svg` and `clean.svg` as untrusted XML.
- Reject `script`, `foreignObject`, external links, external CSS, remote fonts,
  and large base64 payloads.
- Insert composite SVG assets into PPTX as a single object.
- Use `preview.png` for local screenshot rendering; do not execute SVG content.
