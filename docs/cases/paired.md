# How many participants reacted faster afterward?

[Gallery](../gallery.md) · [Compare styles](../comparison.md#paired) · [Installation](../install.md) · [简体中文](paired.zh-CN.md)

**Paired slope chart** · Behavioral science · `paired`

[![Paired reaction times in milliseconds. Ten lines fall after the intervention and two rise.](../../gallery/paired/figure.png)](../../gallery/paired/figure.png)

[PNG](../../gallery/paired/figure.png) · [SVG](../../gallery/paired/figure.svg) · [Outlined SVG](../../gallery/paired/outlined.svg) · [PDF](../../gallery/paired/figure.pdf) · [CSV](../../gallery/paired/data.csv) · [Manifest](../../gallery/paired/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Paired reaction times in milliseconds. Ten lines fall after the intervention and two rise.

## When to use this chart

Track the direction and size of changes within individuals. A downward line means a faster response. Circles mark decreases, triangles mark increases and squares mark ties. Independent groups have no natural pairs. Compare their distributions instead.

**Watch for misinterpretation.** A change alone cannot establish causation. Nearby or equal endpoints may hide markers. Check the table before counting.

## What the figure shows

Individual reaction times before and after the intervention, in milliseconds. Connect the two observations in each participant's row. Each line represents one participant.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/paired/`.

```sh
scifig-workflow gallery --case paired --out figures
```

## Use your data

Save [data.csv](../../gallery/paired/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Give at least two unique `participant` IDs, one per row. Both `before_ms` and `after_ms` must be positive reaction times in milliseconds.

Match records by participant ID before filling the two time columns. Document any pairs lost to follow-up.

```sh
scifig-workflow gallery --case paired --input MY.csv --out figures-custom
```
