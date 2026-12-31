---
name: scifig-scientific-design-system
description: "Define reusable styles and check typography, contrast and non-color cues at final size. 统一系列图的颜色、标记、字号和成图尺寸。"
---

# Keep encodings stable across figures

## Workflow

1. Collect the final widths, background, output medium, label languages and recurring series names. Create a small style table with one row per series and columns for name, order, color, marker and line style.
2. Choose `paper` for a manuscript, `mono` for a one-color proof or `talk` for larger type. Render at the intended width in millimeters. Avoid a second unrecorded scale change in layout software.
3. Keep the order of first appearance of each group stable across tables. The CLI assigns styles by this order. If a group is absent, positions may shift. In that case use an explicit name-to-style mapping in plotting code and retain it with the figures.
4. Check the smallest tick, minus signs, superscripts and any non-Latin text in the exported file. Supply `--font` with an installed family covering all labels when needed. Record the family and theme with the style table.

## Example

Create two proofs from the same synthetic table in an empty directory.

```sh
scifig-workflow sample style.csv
scifig-workflow plot style.csv --x minute --y temperature_C --group site --theme paper --width-mm 120 --out color
scifig-workflow plot style.csv --x minute --y temperature_C --group site --theme mono --width-mm 120 --out mono
scifig-workflow check mono/figure.pdf --width-mm 120
```

Compare `color/figure.png` and `mono/figure.png` at the same size. Match North to circles and South to squares in both. Trace the two series through the crossing between minutes 15 and 20.

## Checks and limits

A monochrome redraw removes series color as a cue. Also inspect the actual color export converted to grayscale, since neighboring colors can have similar luminance. Check thin strokes and small markers on the destination background. Record any collisions and the changes needed. A theme alone cannot guarantee legibility.
