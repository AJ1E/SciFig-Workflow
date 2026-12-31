# When did river monitoring lose observations?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](outage.zh-CN.md)

**Gapped time series** · Hydrology · `outage`

[![Hourly river temperatures over 72 hours with no line across missing hours 30 through 38.](../../gallery/outage/figure.png)](../../gallery/outage/figure.png)

[PNG](../../gallery/outage/figure.png) · [SVG](../../gallery/outage/figure.svg) · [Outlined SVG](../../gallery/outage/outlined.svg) · [PDF](../../gallery/outage/figure.pdf) · [CSV](../../gallery/outage/data.csv) · [Manifest](../../gallery/outage/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Hourly river temperatures over 72 hours with no line across missing hours 30 through 38.

## When to use this chart

Show when a regularly sampled sensor stopped reporting and when readings resumed. For irregular sampling, define what constitutes a gap before using an hourly rule.

**Watch for misinterpretation.** The gap leaves the peak and minimum during the outage unknown. A flat line would imply a measured constant.

## What the figure shows

Observed river temperature in degrees Celsius at each available hour. Connect consecutive hourly observations. Leave a gap across missing hours and do not interpolate temperatures.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/outage/`.

```sh
scifig-workflow gallery --case outage --out figures
```

## Use your data

Save [data.csv](../../gallery/outage/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Give at least two distinct nonnegative integer `hour` values since the start and their observed `temperature_C` in °C.

Keep the original elapsed hours and omit missing rows. For example, jump from hour 29 to 39 without renumbering.

```sh
scifig-workflow gallery --case outage --input MY.csv --out figures-custom
```
