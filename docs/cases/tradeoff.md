# Which models are on the energy–accuracy frontier?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](tradeoff.zh-CN.md)

**Pareto scatter plot** · Efficient inference · `tradeoff`

[![Energy versus accuracy for eight models. A, B, D, F and H form the Pareto frontier.](../../gallery/tradeoff/figure.png)](../../gallery/tradeoff/figure.png)

[PNG](../../gallery/tradeoff/figure.png) · [SVG](../../gallery/tradeoff/figure.svg) · [Outlined SVG](../../gallery/tradeoff/outlined.svg) · [PDF](../../gallery/tradeoff/figure.pdf) · [CSV](../../gallery/tradeoff/data.csv) · [Manifest](../../gallery/tradeoff/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Energy versus accuracy for eight models. A, B, D, F and H form the Pareto frontier.

## When to use this chart

Shortlist models when lower energy and higher accuracy both matter. Circles mark the frontier and crosses mark dominated models. Keep results from different devices or test sets separate unless the measurements are comparable.

**Watch for misinterpretation.** A frontier point is one option. Choosing a winner still requires a budget or an accuracy target.

## What the figure shows

Pareto frontier for lower energy per prediction and higher accuracy. Keep a model on the frontier unless another uses at most as much energy and achieves at least as much accuracy, with a strict improvement on at least one measure.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/tradeoff/`.

```sh
scifig-workflow gallery --case tradeoff --out figures
```

## Use your data

Save [data.csv](../../gallery/tradeoff/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use 2–12 unique `model` names. `energy_mJ` is positive energy per prediction in millijoules. `accuracy_pct` is accuracy from 0 to 100%.

Divide total energy by prediction count. Record 92% as `92`. Use one hardware and workload protocol.

```sh
scifig-workflow gallery --case tradeoff --input MY.csv --out figures-custom
```
