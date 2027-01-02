---
name: scifig-paper-export
description: "Prepare editable, outlined and raster figure files and verify them in the destination document. 导出可编辑、转曲与位图版本，核验插入文稿后的显示。"
---

# Export a figure for a manuscript

## Workflow

1. Record the intended placement width, accepted formats, color mode and any specified font or resolution requirements. Identify whether the recipient needs to edit labels. Keep a source copy with data and code.
2. Render in a fresh output directory at the intended width. Choose a PDF for a print proof, `figure.svg` for live SVG text, `outlined.svg` for glyph shapes, or `figure.png` for a raster-only destination. Preserve both SVG variants when sharing editable work.
3. Inspect the chosen file at placement size. Test a label containing units and symbols for copy/paste, substitution and alignment. Check thin lines, transparency and clipping in the actual receiving application.
4. Export a real manuscript proof and compare the placed figure against the standalone original: run `scifig-workflow placement <figure.pdf> --profile <chinese_a4_146_5|ieee_single|ieee_double|acm_single|nature_single|...>` (or `--docx <template.docx>` / `--latex-expr "0.95\linewidth"`), and when Classic + Word COM or TeX Live are installed run `scifig-classic placement-verify --figure <outlined.svg|figure.pdf> --backend both --width-mm <width> --out <proof_dir>` to inspect rendered Word/LaTeX page PNGs for font substitution, CJK glyphs, rasterization, clipping and figure–caption splits. Deliver the requested formats, dimensions, caption, concise alt text and manifest. Check labels and metadata before sharing.

## Example

Render a synthetic sensor figure for a 127 mm slot in an empty directory.

```sh
scifig-workflow sample proof.csv
scifig-workflow plot proof.csv --x minute --y temperature_C --group site --width-mm 127 --dpi 300 --xlabel "Time (min)" --ylabel "Temperature (°C)" --out proof
scifig-workflow check proof/figure.png --width-mm 127
scifig-workflow check proof/figure.svg --width-mm 127
scifig-workflow check proof/outlined.svg --width-mm 127
```

At 127 mm (5 inches), expect about 1500 pixels across at 300 ppi. Verify that degree symbols and the gap in North survive import. The outlined SVG should lose live text. Keep the plot source for label changes.

## Checks and limits

A PNG has fixed pixels. Enlarging it lowers effective resolution. Raising DPI cannot enlarge a small vector label. A receiving application may rasterize a layer, substitute a font or crop an annotation. Document the observed result for that application and export path. Use a dedicated color workflow if the recipient specifies a press profile.
