# Harness Engineering Reference

Source: <https://openai.com/index/harness-engineering/>

This repository follows these constraints from the OpenAI harness-engineering
write-up:

- Start with a scaffold that agents can navigate.
- Keep `AGENTS.md` short and use it as a table of contents.
- Treat structured `docs/` content as the repository knowledge system.
- Prefer progressive disclosure over one large instruction file.
- Encode architecture and taste as mechanical checks.
- Make the application legible to agents through screenshots, logs, metrics,
  structured outputs, and local drivers.
- Treat plans and feedback loops as first-class repository artifacts.
- When the agent fails, improve the environment rather than asking it to
  "try harder."

For this project, "application legibility" means a local command can:

1. Build a spec from an image.
2. Generate a PPTX package.
3. Render a screenshot from that PPTX package.
4. Compare the screenshot against the source.
5. Apply bounded repairs and emit a machine-readable report.
