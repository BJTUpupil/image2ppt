# Pipeline Design

## Stage 1: image2

The image analyzer reads a source raster and creates a `PresentationSpec` with
one slide. The default extractor preserves fidelity by placing the image as a
full-slide image element. It also records image dimensions and sampled color
metadata for later repair.

## Stage 2: SlideSpec

`SlideSpec` is represented by `PresentationSpec` in `src/image2ppt/types.py`.
The schema is strict enough for agents to reason about and loose enough for
future extractors to add additional elements.

## Stage 3: PPTX

The PPTX writer emits a constrained OOXML package. It writes:

- Slides and relationships.
- Embedded media.
- Embedded `slidespec.json`.
- Embedded `asset-map.json`.

The writer avoids opaque dependencies in the critical path.

## Stage 4: screenshot-diff

The screenshot renderer opens the PPTX package, extracts the embedded spec and
media, renders each slide to PNG with Pillow, and compares output against a
reference image. Diff metrics include mean absolute error, root mean square
error, max channel error, changed-pixel ratio, and pass/fail.

## Stage 5: repair

The repair service applies bounded deterministic actions. The first policy is
simple:

- If a full-slide image uses aspect-preserving fit and the visual diff is too
  high, switch it to `stretch`.
- Refresh the background color from the reference image sample.
- Stop when the diff threshold passes or the iteration budget is exhausted.

Every repair attempt writes a log entry.
