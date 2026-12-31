# Test the page your readers will see

[Home](../README.md) · [Submission profiles](journals.md) · [File checks](checks.md) · [简体中文](placement.zh-CN.md)

At the same **88.9 mm** placement, reducing a wide PDF shrank the labels to **4.88 pt**. Drawing the chart at column width kept them at **10 pt**. The blue sensor still has a gap at minute 10 in both views.

[![Two figures placed side by side on a LaTeX page. The reduced original has small labels. The reflowed chart uses fewer ticks and bigger labels.](../assets/column-proof.png)](../assets/column-proof.png)

Left and right are a single crop from the rendered page. Both use the [same ten synthetic measurements](../src/scifig_workflow/sample.csv), identical ranges and the same order of observations. The right chart uses more height, with fewer ticks and wider strokes on paper. The altered aspect ratio affects apparent slope. Compare the values on the axes.

## Recreate the page

From an installed source checkout with `pdflatex`, `geometry` and `graphicx` available, run the [proof script](../tools/placement.py) in a fresh directory. TeX is optional for the rest of the workflow.

```sh
python tools/placement.py --out proof
scifig-workflow check proof/wide/figure.pdf --width-mm 88.9
scifig-workflow check proof/narrow/figure.pdf --width-mm 88.9
scifig-workflow check proof/proof.pdf
```

Open `proof/proof.pdf` and `proof/measurements.json`. The script includes the wide vector PDF twice and the narrow PDF once in an A4 document. Use the actual page size when checking the manuscript. Setting `--width-mm 88.9` on the whole page would scale the entire page down to one column.

| Placement | Smallest live type | Minimum stroke |
| --- | ---: | ---: |
| Wide PDF at 182 mm | 10 pt | 0.60 pt |
| Wide PDF scaled to 88.9 mm | 4.8846 pt | 0.2931 pt |
| Redrawn at 88.9 mm | 10 pt | 0.60 pt |
| Measured minimum on the compiled page | 4.8846 pt | 0.2931 pt |

In this Windows run the smallest label was in `page[1]/Im1@18/F1@37`. The page check raised `small_text`. The six font entries counted by placement refer to five distinct embedded font resources. The wide figure appears twice. Object numbers depend on the exporter. The [PDF checker](../src/scifig_workflow/audit.py) follows Form XObjects and page transforms. Under a nonuniform transform it reports a lower bound on stroke width. Strokes below 0.25 pt trigger a generic warning. An outline, raster label or cropped object can still need manual inspection.

Check the actual manuscript, including captions and figures placed by other editors. The example exercises LaTeX. It does not test Word automation, a particular publisher's class file or a physical printer. Keep TeX logs local because they may contain machine paths.
