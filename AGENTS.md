# image2ppt Agent Map

This repository is built for agent-first development. Keep this file short.
Use it as a table of contents, then open the linked source of truth.

## Start Here

- Product goal: `docs/product-specs/image2ppt-toolchain.md`
- Architecture and package boundaries: `ARCHITECTURE.md`
- Pipeline design: `docs/design-docs/pipeline.md`
- SVG asset harness: `docs/design-docs/svg-assets.md`
- Harness engineering notes: `docs/references/harness-engineering.md`
- Reliability expectations: `docs/RELIABILITY.md`
- Quality tracker: `docs/QUALITY_SCORE.md`
- Security notes: `docs/SECURITY.md`
- Active and completed plans: `docs/exec-plans/`

## Working Rules

- Prefer repository-local facts over memory or chat history.
- Keep new code in the fixed layers described in `ARCHITECTURE.md`.
- Add or update mechanical checks when adding a new invariant.
- Make CLI behavior reproducible with local files and no network by default.
- Store long explanations in `docs/`; keep prompts and comments concise.
- When a run fails, improve the harness, docs, or diagnostics so the next
  agent can see the failure without human copy/paste.

## Verification

Run the local harness before handing off:

```powershell
python scripts/run_harness.py
```

For focused checks:

```powershell
python scripts/check_architecture.py
python -m unittest discover -s tests
```
