---
name: scifig-kalman-visualization
description: "Plot Kalman filter error traces and distinguish receiver noise, state covariance and consistency diagnostics. 绘制卡尔曼滤波误差，区分测量噪声、状态协方差和一致性检验。"
---

# Compare filter errors against a reference

## Workflow

1. Establish timestamp, coordinate frame, component, unit and error sign. Align reference and estimates without using future measurements in a causal filter. Record gaps, delays and initialization.
2. Compute signed position errors by subtracting the reference from each measurement and estimate. Show observations and reported noise separately from the estimates. Mark periods of degraded sensing and keep the time axis aligned.
3. Compare bias and root mean square error over the same predeclared windows. For errors `e`, compute `sqrt(mean(e**2))`. State the time window, valid count and reference quality. Report multiple independent runs separately when available.
4. Return the chart, comparison table and assumptions. Identify whether each band shows a sensor SD, posterior model uncertainty or observed variability across runs.

## Example

Run in a fresh folder to generate a synthetic navigation comparison.

```sh
scifig-workflow gallery --case kalman --seed 42 --out demo
scifig-workflow check demo/kalman/figure.pdf --width-mm 160
```

Read `demo/kalman/data.csv`. At 40 seconds check `gnss_m - truth_m` against the top panel. Compare `fixed_m - truth_m` and `adaptive_m - truth_m` below. Sensor SD rises from 1.2 to 8 m during seconds 40–79. The shaded region spans ±1 reported sensor SD about zero. With `--input` the case draws supplied estimates on consecutive integer seconds starting at zero.

## Checks and limits

A single trace cannot establish consistency. For normalized estimation error squared (NEES), obtain state truth and the matching covariance P. For normalized innovation squared (NIS), use the innovation and its covariance S. Validate positive definiteness and compute the quadratic form via a linear solve. Under the consistent linear Gaussian model, the mean over M independent runs at one instant has reference distribution χ²(Md)/M, with d the corresponding vector dimension. Consecutive timestamps may be correlated. The example CSV lacks P and S.
