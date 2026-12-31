---
name: scifig-pdf-preflight
description: "Check PDF, SVG, PNG or TIFF dimensions, font evidence and effective image resolution before submission. 检查 PDF、SVG、PNG 或 TIFF 的放置尺寸、字体证据与有效分辨率。"
---

# Inspect an exported file at placement size

## Workflow

1. Obtain the exact exported file and intended width in millimeters. For a standalone figure use the figure slot width. For a complete PDF page use its actual page width or omit the override. Applying the figure width to an entire page scales every item.
2. Run `scifig-workflow check`. Record dimensions, `min_text_pt`, `effective_ppi` and the relevant `fonts` and `images` entries. For a multipage PDF inspect `pages` and the affected page numbers. Review each finding's code, severity, object and message.
3. Compare measured values with the recipient's stated requirements. Trace a low-resolution image to its source or placement. Check whether font substitution changes symbols or line breaks. Regenerate the export and repeat the measurement after changes.
4. Return a per-file record of target width, measured values, manual checks, changes and any unknowns.

## Example

Run both checks on the same synthetic figure in a fresh folder.

```sh
scifig-workflow gallery --case box --seed 42 --out proof
scifig-workflow check proof/box/figure.pdf --width-mm 160
scifig-workflow check proof/box/figure.pdf --width-mm 80
```

Compare `min_text_pt` at both widths. Halving the width halves the measurable text size. If a bitmap is present, the same pixels occupy half the width and its effective ppi doubles.

## Checks and limits

A null measurement may mean the object is absent or unmeasurable. Outlines and scanned labels lack live text. A detected text operator cannot guarantee editability in the receiving tool. Inspect the rendered page at print size for overlap, legibility and missing content. A successful command can include warnings and manual checks. Verify current submission requirements separately.
