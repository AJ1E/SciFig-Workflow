# How much do event rates differ by outcome?

[Gallery](../gallery.md) · [Compare styles](../comparison.md#intervals) · [Installation](../install.md) · [简体中文](intervals.zh-CN.md)

**Dot and interval plot** · Clinical research · `intervals`

[![Six differences with 95% intervals. Pain relief shows the largest difference at +15.2 percentage points.](../../gallery/intervals/figure.png)](../../gallery/intervals/figure.png)

[PNG](../../gallery/intervals/figure.png) · [SVG](../../gallery/intervals/figure.svg) · [Outlined SVG](../../gallery/intervals/outlined.svg) · [PDF](../../gallery/intervals/figure.pdf) · [CSV](../../gallery/intervals/data.csv) · [Manifest](../../gallery/intervals/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Six differences with 95% intervals. Pain relief shows the largest difference at +15.2 percentage points.

## When to use this chart

Compare event rates in two independent groups on the percentage point scale. Zero means equal rates. For paired outcomes or sparse events, choose an interval method appropriate to that design.

**Watch for misinterpretation.** A change from 10% to 12% is +2 percentage points. The intervals have no adjustment for multiple comparisons. Use unrounded limits to judge whether an interval includes zero.

## What the figure shows

Risk difference in percentage points with a two-sided 95% Wald confidence interval for each outcome. Subtract the control event proportion from the treated proportion. Add the two independent binomial variance estimates p(1−p)/n and take the square root. The interval extends about 1.96 standard errors each way. Multiply estimates and limits by 100.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/intervals/`.

```sh
scifig-workflow gallery --case intervals --out figures
```

## Use your data

Save [data.csv](../../gallery/intervals/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use 1–10 unique `outcome` names. Give integer event counts (`treated_events`, `control_events`) and group sizes (`treated_n`, `control_n`). Each group needs at least five events and five non-events per outcome.

Enter counts, keeping the same treatment and control definitions across rows. Check whether more events mean benefit or harm for each outcome.

```sh
scifig-workflow gallery --case intervals --input MY.csv --out figures-custom
```
