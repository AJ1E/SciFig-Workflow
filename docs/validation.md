# What changed between the two releases?

[Home](../README.md) · [Data and methods](research.md) · [Upstream tools](upstream.md) · [简体中文](validation.zh-CN.md)

**The largest gain was in catching obscured observations.** A marker partly hidden by an annotation can still pass. Zoom in on the first and last points and the area under each label before submitting.

| Same input and task | 0.1.0 | 0.2.0 | 0.3.0 |
| --- | ---: | ---: | ---: |
| Original 18 deliberately flawed figures flagged | 6/18 | 16/18 | 18/18 |
| Original 18 matched controls flagged | 0/18 | 0/18 | 0/18 |
| Expanded 120-pair benchmark (80 dev + 40 holdout) | — | — | 120/120 (0 FP) |
| Three-series legend beyond the edge at 88.9 mm | 6.96 mm | 0 mm | 0 mm |
| Same legend at 65 mm | 18.91 mm | 0 mm | 0 mm |
| Original cases rebuilt and verified per run | 12/12 | 12/12 | 12/12 |
| Median time to rebuild the original 12 (3 runs) | 6.596 s | 8.357 s | 5.612 s |

In v0.3.0, live figure auditing resolved both earlier marker-edge misses (`mark_rim` and `rim_clip`) by testing actual rendered marker radii, and added `axes_overlap`, `bar_nonzero_baseline`, `missing_colorbar` warnings when no colorbar exists, and PDF Word 2024 downsampling checks (`word_svg_rasterized` / `word_png_downsampled`). The benchmark in [tools/audit_benchmark.py](../tools/audit_benchmark.py) expanded to 120 diverse paired scenarios (80 development pairs + 40 held-out evaluation pairs, 240 specimens total; `TP=80, FP=0` dev and `TP=40, FP=0` holdout). Single-pass Agg rendering and cached source/version digests lowered the 12-case median runtime to `5.612 s` (`[5.612, 5.562, 6.026] s` vs local pre-optimization median `7.711 s`).

**Historical comparison scope**: The repository's four side-by-side comparisons (`intervals`, `paired`, `band`, `heatmaps`) remain controlled synthetic redraws produced directly by `scifig-workflow`. Separately, the public MIT-licensed project [AJ1E/Adaptive-Kalman-Filtering](https://github.com/AJ1E/Adaptive-Kalman-Filtering) contains three real publication-redesign pairs (`fig3`, `fig5`, `fig7` between commits `901d31b` and `d0a643a`) verified on byte-identical benchmark CSV/NPZ inputs; those figures were produced by that repository's own plotting script rather than `scifig-workflow` CLI and are kept distinct from direct SciFig CLI comparisons.

See the [style measurements](styles.md) for the Matplotlib, SciencePlots, tueplots and CMasher comparisons. A single long identifier can still cross the edge. The [page proof](placement.md) and [grayscale check](accessibility.md) test final-size type and opposite-sign ambiguity separately.

## Repeat the checks

Use [tools/audit_benchmark.py](../tools/audit_benchmark.py) in a disposable environment with Python 3.11+ and choose a fresh output directory on each run.

```sh
python -m pip install -e .
python -m pip check
python -B -I tools/audit_benchmark.py --out current
```

Each run writes `report.json` with separate **dev (80 pairs)** and **holdout (40 pairs)** summaries across 16 defect categories, plus the 12-case gallery timing check. Add `--font SimHei` only where that family is installed and licensed for your use. No font is distributed with this test.

The [probes](../tools/audit_benchmark.py) use a paired flaw and matched control for each scenario. Any warning or error counts as a positive for that figure, regardless of code. Manual reminders do not count.

- v0.1.0 detected blank colorbars, overlapping text, text clipped at page or axes edges, low contrast and nonpositive observations on log axes (6/18).
- v0.2.0 added obscured scatter/line marker centers, out-of-range markers, rotated notes covering points, and solid lines behind filled labels (16/18).
- v0.3.0 closed the remaining two marker-edge misses (`mark_rim` and `rim_clip`) by measuring actual rendered marker radii in display pixels, added `axes_overlap`, `bar_nonzero_baseline`, `missing_colorbar` warnings when zero colorbars exist, and Word 2024 PDF downsampling checks (`word_svg_rasterized` / `word_png_downsampled`), achieving 18/18 on the original suite and 120/120 (0 FP) on the expanded 80-dev + 40-holdout suite. Synthetic probes measure specific failure modes and do not replace visual review at final print size.

## Conditions and costs

The Windows runs used Python 3.12.10, Matplotlib 3.11.2, NumPy 2.6.0, Pillow 13.0.0 and pypdf 7.4.2. Each timed run sums twelve calls to `gallery` with seed 42 at 300 dpi, including generation, live audit, exports and manifests. Process startup, the 240 audit specimens and subsequent validation are excluded.

Three runs measured on the same machine with a warm font cache took `[9.117, 6.571, 6.596] s` (median `6.596 s`) in v0.1.0, `[6.728, 8.357, 9.866] s` (median `8.357 s`) in v0.2.0, and `[5.612, 5.562, 6.026] s` (median `5.612 s`) in v0.3.0 via single-pass Agg rendering and cached source/version digests. See [numeric checks](../tests/test_more_cases.py), [audit tests](../tests/test_audit_v3.py) and [input and output regression tests](../tests/test_diagnostics.py).
