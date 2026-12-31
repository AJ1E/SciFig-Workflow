---
name: scifig-scientific-statistics
description: "Check independent units, pairing, interval methods and the meaning of error bars or bands. 核对独立样本、配对关系、区间估计与误差带含义。"
---

# Choose and explain an uncertainty display

## Workflow

1. Name the quantity being estimated, comparison direction, sampling unit and number of independent observations. Preserve identifiers for pairs, clusters and repeated measurements. Record exclusions and missing pairs.
2. Match the display to the claim. Show observed points for sparse groups, paired changes for matched measurements and a confidence interval for an estimate with a justified sampling model. Name the interval method, level and assumptions. Distinguish sample SD, standard error and confidence limits in the caption.
3. If resampling, preserve the design. Resample whole pairs for paired differences, independent clusters for cluster sampling or blocks with a justified length for dependent sequences. Save the seed, replicate count and method. Check whether the number of independent units supports inference.
4. Recompute one interval independently. Report the estimate, units, denominators, method and whether the intervals are pointwise or simultaneous.

## Example

In a fresh folder, generate synthetic independent two-arm counts.

```sh
scifig-workflow gallery --case intervals --seed 42 --out demo
scifig-workflow check demo/intervals/figure.pdf --width-mm 175
```

Take the first row of `demo/intervals/data.csv`. Divide events by the corresponding arm totals to get proportions `p1` and `p0`. The difference is `100 * (p1 - p0)` percentage points. Add and subtract `100 * 1.96 * sqrt(p1*(1-p1)/n1 + p0*(1-p0)/n0)` for approximate 95% Wald limits. Compare the rounded estimate of +15.2 percentage points with the first diamond.

## Checks and limits

These are per-outcome, large-sample intervals assuming independent arms. Near a boundary, with sparse counts, paired responses or clustering, choose a suitable alternative. Multiple outcomes need an explicit plan if making joint claims. For supplied intervals, `plot --low` and `--high` draw endpoints computed upstream. Keep that calculation with the chart.
