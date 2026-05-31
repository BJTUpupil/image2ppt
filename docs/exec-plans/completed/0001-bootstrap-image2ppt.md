# Bootstrap image2ppt Toolchain

## Objective

Create the first agent-legible implementation of the image2ppt toolchain:

```text
image2 -> SlideSpec -> PPTX -> screenshot-diff -> repair
```

## Status

- [x] Create repository knowledge map and docs.
- [x] Implement layered Python package.
- [x] Add harness scripts and tests.
- [x] Run end-to-end validation.

## Decisions

- Use a local deterministic PPTX renderer based on embedded SlideSpec metadata.
- Keep the default critical path free of network and GUI dependencies.
- Enforce architecture with a custom AST-based checker.

## Validation

`python scripts/run_harness.py` passes and writes artifacts under
`build/harness/run`.
