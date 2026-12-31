# Which district has more concentrated income?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](lorenz.zh-CN.md)

**Lorenz curves** · Economics · `lorenz`

[![The East curve bows farther below equality. Its Gini coefficient is 0.528, compared with 0.192 for West.](../../gallery/lorenz/figure.png)](../../gallery/lorenz/figure.png)

[PNG](../../gallery/lorenz/figure.png) · [SVG](../../gallery/lorenz/figure.svg) · [Outlined SVG](../../gallery/lorenz/outlined.svg) · [PDF](../../gallery/lorenz/figure.pdf) · [CSV](../../gallery/lorenz/data.csv) · [Manifest](../../gallery/lorenz/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** The East curve bows farther below equality. Its Gini coefficient is 0.528, compared with 0.192 for West.

## When to use this chart

Compare relative income concentration among equally weighted households. For unequal survey weights or negative incomes, use an estimator that handles those features explicitly.

**Watch for misinterpretation.** A larger Gini indicates greater inequality but says nothing about mean income. If curves cross, compare specific shares as well.

## What the figure shows

Empirical Lorenz curves and unadjusted sample Gini coefficients by district. Sort households by increasing income within each district. Starting at the origin, plot cumulative income share against cumulative household share. Subtract twice the trapezoidal area under each curve from one to get its Gini coefficient.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/lorenz/`.

```sh
scifig-workflow gallery --case lorenz --out figures
```

## Use your data

Save [data.csv](../../gallery/lorenz/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use two `district` names and at least two unique `household` IDs per district. Enter nonnegative `income` with a positive total per district.

Use the same income definition and accounting period. Keep zero-income households in the denominator.

```sh
scifig-workflow gallery --case lorenz --input MY.csv --out figures-custom
```
