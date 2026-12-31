---
name: scifig-figure-data-audit
description: "Audit the source, transformations and plotted values of a scientific figure, including missing observations. 追踪原始数据、转换和图中数值，检查缺测与图注。"
---

# Trace marks back to data

## Workflow

1. Record the original file hash, row count, column units and unique observation key. Work from a copy. Trace each filter, join, unit conversion and aggregation to the plotting table. Reconcile excluded and duplicated records at each step.
2. Link source columns to axes, marks and legend labels. Check denominators, missing intervals, logarithmic domains, ordering and any smoothing. Recompute an ordinary point and a boundary case independently of the plotting code.
3. Compare the saved manifest to the actual input and rendered file. In Python run `import hashlib` and `from pathlib import Path`, then compute `hashlib.sha256(Path("observations.csv").read_bytes()).hexdigest()`. Compare with `input_sha256`. Use `files` in the manifest for output digests.
4. Return a discrepancy table with source key, expected value, rendered observation, evidence, proposed correction and recheck result. Keep the underlying data separate from any public report.

## Example

Run in a new directory with the synthetic sample.

```sh
scifig-workflow sample observations.csv
scifig-workflow plot observations.csv --x minute --y temperature_C --group site --out audit
scifig-workflow check audit/figure.pdf --width-mm 160
```

Check `audit/manifest.json` for ten data rows and one missing y. In `audit/figure.png` match South at minute 10 to 12.1 °C. At the same minute North should have neither a marker nor a connecting line. Expect nine observations across two series.

## Checks and limits

A matching digest identifies the supplied bytes. It cannot establish how they were collected, validate a statistic or prove that the manuscript embeds the checked export. A file check inspects structure. If the original data or code are unavailable, separate visual findings from unverified numerical claims.
