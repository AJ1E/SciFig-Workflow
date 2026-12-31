# Which frequencies dominate the vibration?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](spectrum.zh-CN.md)

**Waveform and spectrum** · Vibration analysis · `spectrum`

[![A one-second record sampled at 256 Hz has a dominant peak at 12 Hz and a smaller peak at 36 Hz.](../../gallery/spectrum/figure.png)](../../gallery/spectrum/figure.png)

[PNG](../../gallery/spectrum/figure.png) · [SVG](../../gallery/spectrum/figure.svg) · [Outlined SVG](../../gallery/spectrum/outlined.svg) · [PDF](../../gallery/spectrum/figure.pdf) · [CSV](../../gallery/spectrum/data.csv) · [Manifest](../../gallery/spectrum/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** A one-second record sampled at 256 Hz has a dominant peak at 12 Hz and a smaller peak at 36 Hz.

## When to use this chart

Identify periodic components in a uniformly sampled, approximately stationary signal. For frequency changes over time, consider a spectrogram. Verify anti-alias filtering at acquisition.

**Watch for misinterpretation.** The plotted heights are peak amplitudes. Off-bin tones spread across frequencies with the rectangular window. A bin maximum can underestimate the true amplitude.

## What the figure shows

Raw acceleration and a one-sided peak amplitude spectrum in m/s². Order the N samples by time and subtract the sample mean for the spectrum. Take the magnitude of the real-input FFT divided by N. Double all bins except DC and the Nyquist bin when present. Use a rectangular window with no padding.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/spectrum/`.

```sh
scifig-workflow gallery --case spectrum --out figures
```

## Use your data

Save [data.csv](../../gallery/spectrum/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Use at least eight distinct nonnegative times `time_s` in seconds and signed accelerations `acceleration_m_s2` in m/s².

Keep intervals within one part per million of the mean interval. Use one uninterrupted record and retain full timestamp precision.

```sh
scifig-workflow gallery --case spectrum --input MY.csv --out figures-custom
```
