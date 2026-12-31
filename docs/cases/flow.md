# How many specimens reached the final analysis?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](flow.zh-CN.md)

**Count flowchart** · Laboratory methods · `flow`

[![Of 240 specimens, 15 fail QC and 11 fail the assay, leaving 214 for analysis.](../../gallery/flow/figure.png)](../../gallery/flow/figure.png)

[PNG](../../gallery/flow/figure.png) · [SVG](../../gallery/flow/figure.svg) · [Outlined SVG](../../gallery/flow/outlined.svg) · [PDF](../../gallery/flow/figure.pdf) · [CSV](../../gallery/flow/data.csv) · [Manifest](../../gallery/flow/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Of 240 specimens, 15 fail QC and 11 fail the assay, leaving 214 for analysis.

## When to use this chart

Account for every specimen across two successive decisions with mutually exclusive outcomes. If specimens split into aliquots or return for repeat testing, draw a diagram that distinguishes those units.

**Watch for misinterpretation.** The numbers count specimens. Box size and arrow width carry no information about volume or probability.

## What the figure shows

Specimen counts at each processing stage. Check that the count entering each decision equals the sum of the retained and excluded counts. Place counts in labeled boxes linked by arrows.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/flow/`.

```sh
scifig-workflow gallery --case flow --out figures
```

## Use your data

Save [data.csv](../../gallery/flow/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use one row for each of the five `stage` labels below and a nonnegative integer `count` in specimens.

Keep the labels unchanged. Check `Collected = Assayed + QC exclusions` and `Assayed = Analyzed + Assay failures`.

```sh
scifig-workflow gallery --case flow --input MY.csv --out figures-custom
```
