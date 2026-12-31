# Where did the drifter loop back?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](trajectory.zh-CN.md)

**Time-colored trajectory** · Oceanography · `trajectory`

[![Over 120 minutes the drifter traces two loops while drifting east. A circle marks the start and a square marks the end.](../../gallery/trajectory/figure.png)](../../gallery/trajectory/figure.png)

[PNG](../../gallery/trajectory/figure.png) · [SVG](../../gallery/trajectory/figure.svg) · [Outlined SVG](../../gallery/trajectory/outlined.svg) · [PDF](../../gallery/trajectory/figure.pdf) · [CSV](../../gallery/trajectory/data.csv) · [Manifest](../../gallery/trajectory/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Over 120 minutes the drifter traces two loops while drifting east. A circle marks the start and a square marks the end.

## When to use this chart

Trace one moving object in a local plane with the same length scale on both axes. For longitude and latitude, project the coordinates to a suitable local metric grid first.

**Watch for misinterpretation.** Straight segments connect fixes even across long gaps. A crossing can represent visits at very different times. Inspect timestamps before inferring speed.

## What the figure shows

East and north displacements in meters at equal spatial scale. Sort fixes by elapsed minutes. Connect consecutive positions with straight segments colored by midpoint time. Mark the first and last fixes with a circle and a square.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/trajectory/`.

```sh
scifig-workflow gallery --case trajectory --out figures
```

## Use your data

Save [data.csv](../../gallery/trajectory/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use unique nonnegative elapsed minutes `time_min` and signed meter offsets `east_m` and `north_m`. Include at least two distinct positions.

Use one origin for all fixes. Split the track at outages before plotting if the gaps matter.

```sh
scifig-workflow gallery --case trajectory --input MY.csv --out figures-custom
```
