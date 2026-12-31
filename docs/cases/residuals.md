# Does a straight calibration line miss a pattern?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](residuals.zh-CN.md)

**Residual plot** · Analytical chemistry · `residuals`

[![Forty residuals form an arch, mostly negative at both ends and positive in the middle of the fitted range.](../../gallery/residuals/figure.png)](../../gallery/residuals/figure.png)

[PNG](../../gallery/residuals/figure.png) · [SVG](../../gallery/residuals/figure.svg) · [Outlined SVG](../../gallery/residuals/outlined.svg) · [PDF](../../gallery/residuals/figure.pdf) · [CSV](../../gallery/residuals/data.csv) · [Manifest](../../gallery/residuals/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Forty residuals form an arch, mostly negative at both ends and positive in the middle of the fitted range.

## When to use this chart

Look for curvature or changes in spread after a straight-line calibration. To check drift over time, plot residuals against acquisition order as well.

**Watch for misinterpretation.** With an intercept, mean residual is zero by construction. A curved pattern may still signal model bias.

## What the figure shows

Observed response minus fitted response, plotted against fitted response in millivolts. Fit one ordinary least squares line with an intercept to response versus standard concentration. Subtract each prediction from the corresponding observation. Display an exact fit as zero when all residuals are within 16 machine epsilons of the response scale.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/residuals/`.

```sh
scifig-workflow gallery --case residuals --out figures
```

## Use your data

Save [data.csv](../../gallery/residuals/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Provide at least three observations. `standard_mg_L` is a nonnegative reference concentration in mg/L with at least two distinct values. `response_mV` is the observed signal in mV.

Enter the raw concentration and signal for each reading. The script fits the line again on the supplied rows.

```sh
scifig-workflow gallery --case residuals --input MY.csv --out figures-custom
```
