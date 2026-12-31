# Where and when do temperature anomalies differ?

[Gallery](../gallery.md) · [Compare styles](../comparison.md#heatmaps) · [Grayscale proof](../accessibility.md) · [Installation](../install.md) · [简体中文](heatmaps.zh-CN.md)

**Shared-scale heatmaps** · Aquatic science · `heatmaps`

[![Two heatmaps share a −3 to +3 °C scale. The largest warm anomaly is at the Inlet surface in July.](../../gallery/heatmaps/figure.png)](../../gallery/heatmaps/figure.png)

[PNG](../../gallery/heatmaps/figure.png) · [SVG](../../gallery/heatmaps/figure.svg) · [Outlined SVG](../../gallery/heatmaps/outlined.svg) · [PDF](../../gallery/heatmaps/figure.pdf) · [CSV](../../gallery/heatmaps/data.csv) · [Manifest](../../gallery/heatmaps/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Two heatmaps share a −3 to +3 °C scale. The largest warm anomaly is at the Inlet surface in July.

## When to use this chart

Compare departures from a reference at matching depths and months. Depth increases downward. Every row has equal height even if depth intervals vary. If observations are missing, use a display that marks missing cells explicitly.

**Watch for misinterpretation.** Zero means the reference temperature was met. It tells you nothing about the absolute temperature.

## What the figure shows

Signed temperature anomalies in degrees Celsius by site, month and depth. Arrange the supplied anomalies as one depth-by-month grid per site. Use a common diverging color scale centered at zero, from −3 to +3 °C.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/heatmaps/`.

```sh
scifig-workflow gallery --case heatmaps --out figures
```

## Use your data

Save [data.csv](../../gallery/heatmaps/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use two `site` names and the same 2–10 nonnegative `depth_m` values in meters. For every site and depth, include each `month` from 1 to 12 once. `anomaly_C` must be between −3 and +3 °C inclusive.

Subtract the reference temperature before import and document the baseline period. For larger anomalies, revise both the scale and its validation in the script.

```sh
scifig-workflow gallery --case heatmaps --input MY.csv --out figures-custom
```
