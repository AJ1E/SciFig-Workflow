# Which weather variables move together?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](correlation.zh-CN.md)

**Correlation matrix** · Meteorology · `correlation`

[![Across 80 days, temperature correlates positively with sunshine at 0.87 and negatively with humidity at −0.91.](../../gallery/correlation/figure.png)](../../gallery/correlation/figure.png)

[PNG](../../gallery/correlation/figure.png) · [SVG](../../gallery/correlation/figure.svg) · [Outlined SVG](../../gallery/correlation/outlined.svg) · [PDF](../../gallery/correlation/figure.pdf) · [CSV](../../gallery/correlation/data.csv) · [Manifest](../../gallery/correlation/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Across 80 days, temperature correlates positively with sunshine at 0.87 and negatively with humidity at −0.91.

## When to use this chart

Scan pairwise linear associations among continuous variables recorded on the same days. For curved associations or influential outliers, inspect scatter plots as well.

**Watch for misinterpretation.** The diagonal is self-correlation. Seasonality can produce strong correlations even without a direct causal link.

## What the figure shows

Pearson correlation coefficients for daily weather measurements. Align all variables by day. Divide each cross-product sum of centered values by the product of the two centered vector lengths. Show one triangle, with circle area proportional to absolute correlation and labels rounded to two decimals.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/correlation/`.

```sh
scifig-workflow gallery --case correlation --out figures
```

## Use your data

Save [data.csv](../../gallery/correlation/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use one row per `day` and `variable` with a numeric `value`. Give 3–6 variables on the same set of at least three days. Each variable must vary.

Keep units consistent within variables. The example uses sunshine hours, temperature in °C, relative humidity in percent, wind speed in m/s and pressure in hPa.

```sh
scifig-workflow gallery --case correlation --input MY.csv --out figures-custom
```
