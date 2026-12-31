# How does film thickness vary by process?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](box.zh-CN.md)

**Box plot with points** · Materials science · `box`

[![Thickness for 20 specimens per process. Spray has the highest median, followed by Dip and Spin.](../../gallery/box/figure.png)](../../gallery/box/figure.png)

[PNG](../../gallery/box/figure.png) · [SVG](../../gallery/box/figure.svg) · [Outlined SVG](../../gallery/box/outlined.svg) · [PDF](../../gallery/box/figure.pdf) · [CSV](../../gallery/box/data.csv) · [Manifest](../../gallery/box/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Thickness for 20 specimens per process. Spray has the highest median, followed by Dip and Spin.

## When to use this chart

Compare medians and spread while keeping individual specimens visible. For repeated measurements of the same specimens, use a plot that preserves specimen identity.

**Watch for misinterpretation.** A point beyond a whisker deserves inspection. Its position alone does not justify deletion.

## What the figure shows

Median and interquartile range (IQR) of thickness by process, with every observation shown. Draw each box from Q1 to Q3. Extend whiskers to the most extreme observations within Q1 − 1.5 IQR and Q3 + 1.5 IQR. Offset points horizontally for legibility.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/box/`.

```sh
scifig-workflow gallery --case box --out figures
```

## Use your data

Save [data.csv](../../gallery/box/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use 2–6 `process` names and at least five unique `specimen` IDs per process. `thickness_nm` is a positive thickness in nanometers.

Keep one measurement per independent specimen. The small horizontal shifts only separate overlapping points.

```sh
scifig-workflow gallery --case box --input MY.csv --out figures-custom
```
