# How do two filters respond when GNSS quality drops?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](kalman.zh-CN.md)

**Position error traces** · Navigation · `kalman`

[![GNSS noise rises from 40 to 79 seconds in the upper panel. Below, the adaptive filter generally has smaller errors during this period.](../../gallery/kalman/figure.png)](../../gallery/kalman/figure.png)

[PNG](../../gallery/kalman/figure.png) · [SVG](../../gallery/kalman/figure.svg) · [Outlined SVG](../../gallery/kalman/outlined.svg) · [PDF](../../gallery/kalman/figure.pdf) · [CSV](../../gallery/kalman/data.csv) · [Manifest](../../gallery/kalman/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** GNSS noise rises from 40 to 79 seconds in the upper panel. Below, the adaptive filter generally has smaller errors during this period.

## When to use this chart

Compare fixed and varying measurement variances on the same one-dimensional position trace. To evaluate field performance, use independent reference positions and check receiver uncertainty calibration.

**Watch for misinterpretation.** The simulated receiver reports the exact noise SD. Performance here cannot establish reliability when reported uncertainties are biased.

## What the figure shows

Signed position errors in meters for GNSS and two constant-velocity Kalman filters. The band spans ±1 reported standard deviation around zero. Subtract the reference position from each observation and each supplied estimate. The simulation compares a fixed measurement variance R with a time-varying R equal to the square of the receiver's reported position standard deviation. Only evaluation uses the simulated truth.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/kalman/`.

```sh
scifig-workflow gallery --case kalman --out figures
```

## Use your data

Save [data.csv](../../gallery/kalman/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use consecutive integer `time_s` values starting at 0, with at least two rows. Enter reference `truth_m`, GNSS observation `gnss_m`, positive reported SD `reported_sd_m` and both estimates `fixed_m` and `adaptive_m` in meters.

Compute both trajectories before import. The plot reads supplied estimates. The simulation uses fixed R = 1.2² m², degraded GNSS SD = 8 m and acceleration SD = 0.12 m/s².

```sh
scifig-workflow gallery --case kalman --input MY.csv --out figures-custom
```
