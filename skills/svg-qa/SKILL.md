---
name: svg-qa
description: Run screenshot QA for an SVG asset inserted into PPTX. Use after SVG PPT insertion or when checking visual regressions for composite SVG assets.
---

# SVG QA

Run the SVG QA command to create a PPTX, render the local screenshot, and diff
the screenshot against `preview.png`.

Pass conditions:

- SVG appears as a complete single object.
- No clipping or aspect distortion.
- Screenshot diff passes threshold.
- PPTX includes SVG media, preview media, SlideSpec, and asset map metadata.
