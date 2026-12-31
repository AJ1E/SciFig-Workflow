# Which tool shows two clusters of deviations?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](density.zh-CN.md)

**Density plot with rugs** · Manufacturing · `density`

[![Each tool has 90 parts. Tool A shows one peak below target. Tool B shows two peaks above target.](../../gallery/density/figure.png)](../../gallery/density/figure.png)

[PNG](../../gallery/density/figure.png) · [SVG](../../gallery/density/figure.svg) · [Outlined SVG](../../gallery/density/outlined.svg) · [PDF](../../gallery/density/figure.pdf) · [CSV](../../gallery/density/data.csv) · [Manifest](../../gallery/density/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Each tool has 90 parts. Tool A shows one peak below target. Tool B shows two peaks above target.

## When to use this chart

Compare the shape of continuous signed measurements. Each tick below the axis marks a part. For bounded measurements near a hard limit, use an empirical distribution or a boundary-aware estimator.

**Watch for misinterpretation.** Changing bandwidth can merge or split peaks. Each curve integrates to one over the real line. Read probabilities from areas, even when a peak exceeds one.

## What the figure shows

Gaussian kernel density estimates of signed deviations from target size, with a rug for each tool. Average unit-area Gaussian kernels centered on each observation. Use Scott's bandwidth separately for each tool, multiplying its sample standard deviation by n to the power −1/5. Show the combined range out to four bandwidths beyond each sample's extremes.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/density/`.

```sh
scifig-workflow gallery --case density --out figures
```

## Use your data

Save [data.csv](../../gallery/density/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use two `tool` names. Each needs five or more unique `part` IDs and varying signed deviations `deviation_um` in micrometers.

Subtract target size from measured size. Plot separately if the shared range exceeds 1,024 times the smaller bandwidth.

```sh
scifig-workflow gallery --case density --input MY.csv --out figures-custom
```
