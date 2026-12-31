---
name: scifig-pdf-layout-review
description: "Render exported manuscript PDFs page by page, run programmatic layout and font/PPI audits, and require direct visual inspection of page PNGs before signing off. 论文PDF逐页版面与视觉审查：程序化检测空白页、页边距、页码、孤行、图文分离与低PPI，并强制亲眼看图签字。"
---

# Audit exported manuscript PDFs page by page

## Workflow

1. Export the PDF from the real target engine (`export_pdf_native` for Word, `compile_latex` for TeX Live, or Typst). Never recreate a paper PDF with ReportLab just to run checks.
2. Render pages and run `scifig.documents.pdf_review.audit_pdf_layout` (or `scifig-classic pdf review`) into a fresh audit folder:
   - Check blank pages (distinguishing intentional duplex chapter blanks from accidental empty pages), margin overflows, and print-edge clipping.
   - Check Roman/Arabic page-number continuity and restart points, orphan headings, widow/orphan lines, figure-caption separation, text bounding-box overlap, stretched or low-PPI images (especially Word's ~200 ppi PNG downsampling and ~96 ppi translucent SVG rasterization), font embedding, CJK tofu/missing glyphs, and text searchability.
   - Combine with `scifig-workflow check` / `scifig-classic preflight` for per-object PDF font and effective PPI verification.
3. **Mandatory visual sign-off**: open and visually inspect the rendered PNG images for all structural pages (cover, declaration, TOC, abstracts, chapter starts, equation/table/figure-dense pages, references), 100% of flagged pages, and systematic sweeps of body pages.
4. Report issues by page number and bounding box, return to the owning skill (`word-formatting`, `latex-typesetting`, `equation-table-citation`, or `paper-figure-review`) to fix, re-export, and re-inspect affected PNGs.

## Example

Review CLI options for programmatic PDF page rendering and layout auditing alongside vector preflight checks:

```sh
scifig-classic pdf review --help
scifig-classic preflight --help
```

## Checks and limits

Text extraction alone never proves a clean layout. Never mark a page or rule `visual_pass` unless its rendered PNG was actually viewed; unviewed pages remain `cannot_auto_verify`. Outlined SVG artwork paths in a PDF are expected vector geometry, not broken text—judge in context alongside image PPI checks.
