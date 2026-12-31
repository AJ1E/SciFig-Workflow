# How do chlorophyll and biomass vary with light?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](panels.zh-CN.md)

**Aligned response panels** · Plant physiology · `panels`

[![Across five light levels, mean chlorophyll declines while mean biomass rises. Each level has six plants.](../../gallery/panels/figure.png)](../../gallery/panels/figure.png)

[PNG](../../gallery/panels/figure.png) · [SVG](../../gallery/panels/figure.svg) · [Outlined SVG](../../gallery/panels/outlined.svg) · [PDF](../../gallery/panels/figure.pdf) · [CSV](../../gallery/panels/data.csv) · [Manifest](../../gallery/panels/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Across five light levels, mean chlorophyll declines while mean biomass rises. Each level has six plants.

## When to use this chart

Compare two responses measured in different units along a shared experimental gradient. To study the relationship between the two measurements within plants, plot them directly against each other.

**Watch for misinterpretation.** The vertical axes have different units. Similar slopes on the page do not imply equal effect sizes. Read light levels at the diamonds because the circles shift sideways to reduce overlap.

## What the figure shows

Individual chlorophyll and biomass measurements and their arithmetic means at each light level. Group plants by light level and calculate each response mean separately. Open circles show individual measurements and connected diamonds show means on two panels with the same light axis.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/panels/`.

```sh
scifig-workflow gallery --case panels --out figures
```

## Use your data

Save [data.csv](../../gallery/panels/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Provide at least two nonnegative `light_umol_m2_s` levels (µmol m⁻² s⁻¹) with at least two unique `plant` IDs per level. Enter positive `chlorophyll_mg_g` (mg/g) and `biomass_g` (g).

Keep both measurements for one plant on the same row. Enter individual values so the script can recompute means.

```sh
scifig-workflow gallery --case panels --input MY.csv --out figures-custom
```
