# Which service features draw the most agreement?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](survey.zh-CN.md)

**Diverging Likert bars** · Transport surveys · `survey`

[![Of 300 responses per item, 229 agree or strongly agree about stop access. Seat availability has only 74 favorable responses.](../../gallery/survey/figure.png)](../../gallery/survey/figure.png)

[PNG](../../gallery/survey/figure.png) · [SVG](../../gallery/survey/figure.svg) · [Outlined SVG](../../gallery/survey/outlined.svg) · [PDF](../../gallery/survey/figure.pdf) · [CSV](../../gallery/survey/data.csv) · [Manifest](../../gallery/survey/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Of 300 responses per item, 229 agree or strongly agree about stop access. Seat availability has only 74 favorable responses.

## When to use this chart

Compare the full response mix for several positively worded statements on one five-point scale. Weighted survey estimates require appropriate weights and design-based uncertainty calculations.

**Watch for misinterpretation.** The dashed line bisects neutral responses. The distance from zero to the right edge includes half of neutral. Add the two green segment widths to get agreement.

## What the figure shows

Five ordered response shares per survey item, with total responses in parentheses. Divide the five counts by their row total. Center the entire neutral segment on zero, placing disagreement to the left and agreement to the right. Each bar spans 100 percentage points.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/survey/`.

```sh
scifig-workflow gallery --case survey --out figures
```

## Use your data

Save [data.csv](../../gallery/survey/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use 1–8 unique `item` names and nonnegative integer counts for `strongly_disagree`, `disagree`, `neutral`, `agree` and `strongly_agree`. Each row must have at least one response.

Align direction across items and report missing responses separately. Use one response per passenger per item.

```sh
scifig-workflow gallery --case survey --input MY.csv --out figures-custom
```
