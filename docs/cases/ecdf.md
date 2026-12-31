# What share of requests finish within a deadline?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](ecdf.zh-CN.md)

**Empirical CDF** · Service performance · `ecdf`

[![Step curves for 120 requests per service. Within 40 ms, Edge completes 98% and Cloud completes 56%.](../../gallery/ecdf/figure.png)](../../gallery/ecdf/figure.png)

[PNG](../../gallery/ecdf/figure.png) · [SVG](../../gallery/ecdf/figure.svg) · [Outlined SVG](../../gallery/ecdf/outlined.svg) · [PDF](../../gallery/ecdf/figure.pdf) · [CSV](../../gallery/ecdf/data.csv) · [Manifest](../../gallery/ecdf/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Step curves for 120 requests per service. Within 40 ms, Edge completes 98% and Cloud completes 56%.

## When to use this chart

At a deadline on the horizontal axis, read the height of each curve. Higher means a larger on-time share. If timeouts censor requests, report them separately or use a method for censored times.

**Watch for misinterpretation.** Read the vertical axis as the share meeting the deadline. The share that misses it is 100% minus the plotted percentage.

## What the figure shows

Right-continuous empirical cumulative distribution of request latency for each service. Sort latencies within each service. At each distinct x, divide the number of requests with latency ≤ x by the total for that service. Ties form a single step.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/ecdf/`.

```sh
scifig-workflow gallery --case ecdf --out figures
```

## Use your data

Save [data.csv](../../gallery/ecdf/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use exactly two `service` names. Within each service, give at least two unique `request` IDs and their nonnegative `latency_ms` in milliseconds.

Use one row per request, retaining repeated latency values. Match the load and observation window across services.

```sh
scifig-workflow gallery --case ecdf --input MY.csv --out figures-custom
```
