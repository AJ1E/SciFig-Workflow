# How much do training runs vary at each epoch?

[Gallery](../gallery.md) · [Compare styles](../comparison.md#band) · [Installation](../install.md) · [简体中文](band.zh-CN.md)

**Mean and SD band** · Machine learning · `band`

[![Accuracy rises and levels off across eight trials. A band shows the mean ±1 sample standard deviation.](../../gallery/band/figure.png)](../../gallery/band/figure.png)

[PNG](../../gallery/band/figure.png) · [SVG](../../gallery/band/figure.svg) · [Outlined SVG](../../gallery/band/outlined.svg) · [PDF](../../gallery/band/figure.pdf) · [CSV](../../gallery/band/data.csv) · [Manifest](../../gallery/band/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Accuracy rises and levels off across eight trials. A band shows the mean ±1 sample standard deviation.

## When to use this chart

Summarize variation across repeated runs measured at the same epochs. Thin lines trace individual trials and the thick line follows the mean. If trials stop early, show their individual trajectories or account for changing sample size explicitly.

**Watch for misinterpretation.** The band describes trial spread. It can extend beyond 0–100% and gives no confidence level for the mean.

## What the figure shows

Mean accuracy across trials and a band of ±1 sample standard deviation at each epoch. Group observations by epoch. Give each trial equal weight and divide the sum of squared deviations by n−1 when computing the variance.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/band/`.

```sh
scifig-workflow gallery --case band --out figures
```

## Use your data

Save [data.csv](../../gallery/band/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Provide at least two `trial` IDs. Each needs the same set of at least two nonnegative integer `epoch` values and one `accuracy_pct` from 0 to 100 per epoch.

Stack the run logs vertically. Use a unique trial ID per run and check for missing epochs before plotting.

```sh
scifig-workflow gallery --case band --input MY.csv --out figures-custom
```
