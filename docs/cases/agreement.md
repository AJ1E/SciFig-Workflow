# How far apart are paired pressure readings?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](agreement.zh-CN.md)

**Bland–Altman plot** · Metrology · `agreement`

[![Across 64 pairs, gauge B reads 1.29 kPa higher on average. The limits of agreement are about −0.84 and +3.41 kPa.](../../gallery/agreement/figure.png)](../../gallery/agreement/figure.png)

[PNG](../../gallery/agreement/figure.png) · [SVG](../../gallery/agreement/figure.svg) · [Outlined SVG](../../gallery/agreement/outlined.svg) · [PDF](../../gallery/agreement/figure.pdf) · [CSV](../../gallery/agreement/data.csv) · [Manifest](../../gallery/agreement/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Across 64 pairs, gauge B reads 1.29 kPa higher on average. The limits of agreement are about −0.84 and +3.41 kPa.

## When to use this chart

Assess two methods in the same units when independent paired differences are approximately normal with stable spread and bias. Repeated pairs per unit need a method that accounts for within-unit dependence.

**Watch for misinterpretation.** The limits describe individual differences. They give no confidence interval for the bias. Decide acceptable tolerances before judging interchangeability.

## What the figure shows

Bland–Altman plot with mean difference and approximate 95% limits of agreement in kPa. For each pair, plot B minus A against the mean of A and B. Add and subtract 1.96 sample standard deviations of the differences from their arithmetic mean to obtain the limits. Zoom to the differences when absolute bias reaches eight sample standard deviations.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/agreement/`.

```sh
scifig-workflow gallery --case agreement --out figures
```

## Use your data

Save [data.csv](../../gallery/agreement/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use at least three unique `pair` IDs and paired readings `gauge_a_kPa`, `gauge_b_kPa` in kPa. Differences must vary.

Match readings at the same pressure. Keep the instrument order fixed. Small samples yield uncertain limits.

```sh
scifig-workflow gallery --case agreement --input MY.csv --out figures-custom
```
