---
name: scifig-figure-composer
description: "Plan and inspect multi-panel figures, common scales, legends, insets and panel references. 组合多面板图，检查坐标对齐、共享色标和图注引用。"
---

# Align related panels

## Workflow

1. Assign each panel a question, source columns, units, range and caption letter. Sketch the reading order and reserve room for common titles, legends and color keys before drawing.
2. Align plot regions along the variable readers compare. In Matplotlib use `fig.subplots(1, 2, sharex=True)` for two views with matching x units and limits. Keep separate y labels when the response units differ.
3. Share a legend only for matching encodings. A shared colorbar also needs the same normalization, colormap, reference value and units. Label an inset's source region and magnification.
4. Check the composed page after export. Verify that panel letters match the caption order and that cropping has preserved shared labels. Return a panel-to-source table with the combined figure.

## Example

Run in an empty folder to compare two responses to illumination in a synthetic experiment.

```sh
scifig-workflow gallery --case panels --seed 42 --out demo
scifig-workflow check demo/panels/figure.pdf --width-mm 170
```

Check `demo/panels/data.csv` for six plants at each of five light levels. For the first level, average `biomass_g` across its six rows. Locate that diamond in panel b. Open circles are individual plants with a small horizontal offset for legibility.

## Checks and limits

The panels use a common light scale. Chlorophyll in mg/g and biomass in g need different y axes. Compare trend directions. The apparent slopes depend on the chosen scales. If labels collide at the target width, reflow the panels or abbreviate with a caption key before reducing type size.
