# How quickly does error fall as the step shrinks?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](convergence.zh-CN.md)

**Log–log error plot** · Numerical analysis · `convergence`

[![Across eight time steps, Euler has a fitted log–log slope of 1.02 and midpoint has a slope of 2.04.](../../gallery/convergence/figure.png)](../../gallery/convergence/figure.png)

[PNG](../../gallery/convergence/figure.png) · [SVG](../../gallery/convergence/figure.svg) · [Outlined SVG](../../gallery/convergence/outlined.svg) · [PDF](../../gallery/convergence/figure.pdf) · [CSV](../../gallery/convergence/data.csv) · [Manifest](../../gallery/convergence/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Across eight time steps, Euler has a fitted log–log slope of 1.02 and midpoint has a slope of 2.04.

## When to use this chart

Estimate an empirical convergence order over a specified grid of step sizes. For zero errors or signed residuals, choose a scale that includes zero.

**Watch for misinterpretation.** Roundoff and coarse steps can distort the fitted slope. The lines join measurements. A fitted slope alone cannot prove the theoretical order.

## What the figure shows

Absolute error at a common final time, with the empirical slope on logarithmic axes for each method. Plot the supplied errors against step size. Estimate the slope by ordinary least squares with an intercept on log error versus log step across all steps. The example integrates exponential decay for one second and compares each result with the exact solution.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/convergence/`.

```sh
scifig-workflow gallery --case convergence --out figures
```

## Use your data

Save [data.csv](../../gallery/convergence/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use two `method` names, each with one positive `abs_error` for each of the same three or more positive time steps `step_s` in seconds.

Keep the final time and reference solution fixed. The example solves y′ = −ky with y(0) = 1 and a shared seeded rate k.

```sh
scifig-workflow gallery --case convergence --input MY.csv --out figures-custom
```
