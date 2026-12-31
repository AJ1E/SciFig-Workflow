# What changed between the two releases?

[Home](../README.md) · [Data and methods](research.md) · [Upstream tools](upstream.md) · [简体中文](validation.zh-CN.md)

**The largest gain was in catching obscured observations.** A marker partly hidden by an annotation can still pass. Zoom in on the first and last points and the area under each label before submitting.

| Same input and task | 0.1.0 | 0.2.0 |
| --- | ---: | ---: |
| Deliberately flawed figures flagged, out of 18 | 6 | 16 |
| Matched controls flagged, out of 18 | 0 | 0 |
| Three-series legend beyond the edge at 88.9 mm | 6.96 mm | 0 mm |
| Same legend at 65 mm | 18.91 mm | 0 mm |
| Original cases rebuilt and verified per run | 12/12 | 12/12 |
| Median time to rebuild the original 12 | 6.596 s | 8.357 s |

See the [style measurements](styles.md) for the Matplotlib, SciencePlots, tueplots and CMasher comparisons. A single long identifier can still cross the edge. The [page proof](placement.md) and [grayscale check](accessibility.md) test final-size type and opposite-sign ambiguity separately.

## Repeat the checks

Use the [0.2.0 source](../tools/audit_benchmark.py) and a disposable environment with Python 3.12. Keep the script fixed, change the installed package and choose new output directories on repeat runs.

```sh
python -m pip install https://github.com/AJ1E/SciFig-Workflow/releases/download/v0.1.0/scifig_workflow-0.1.0-py3-none-any.whl
python -B -I tools/audit_benchmark.py --out first
python -m pip install -e .
python -m pip check
python -B -I tools/audit_benchmark.py --out current
```

Each run writes `report.json` and the images. Add `--font SimHei` only where that family is installed and licensed for your use. Both local runs with Chinese labels preserved four expected strings in SVG and extractable PDF text. The PDF used embedded Type 0 fonts. No font is distributed with this test.

The [probes](../tools/audit_benchmark.py) use a paired flaw and control for each scenario. Any warning or error counts as a positive for that figure, regardless of code. Manual reminders do not count. We reviewed the findings and the rendered pairs. All 36 probe PNG hashes matched between versions.

- Both detected a blank colorbar, overlapping text, text clipped at page or axes edges, low contrast and a nonpositive observation on a log axis.
- The update also found obscured scatter and line markers, markers outside axis limits, rotated notes covering a point and solid segments behind filled labels. A rotated note clear of the marker and a label in a dash gap stayed clear.
- Both missed **partial marker coverage** in `mark_rim` and **partial clipping** in `rim_clip`. These checks use marker centres. They cannot rule out edge damage. This constructed set helped develop the checks. It cannot estimate field accuracy.

## Conditions and costs

The Windows runs used Python 3.12.10, Matplotlib 3.11.2, NumPy 2.6.0, Pillow 13.0.0 and pypdf 7.4.2. The first release was installed from its wheel and the second from editable source. Each timed run sums twelve calls to `gallery` with seed 42 at 300 dpi, including generation, live audit, exports and manifests. Process startup, the 36 probes, subsequent validation and the language test are excluded.

Three runs in alternating order (old then new, new then old, old then new) took 9.117, 6.571 and 6.596 s for the first version and 6.728, 8.357 and 9.866 s for the update. The ranges overlap. These timings describe one machine with a warm font cache.

All twelve CSV hashes matched across versions. Four PNGs changed. The paired chart gained a direction key and the temperature, thickness and flow examples use more general labels. Each run checked 76 non-manifest files. The [nine additional examples](gallery.md) are excluded from the timing comparison. See [numeric checks](../tests/test_more_cases.py) and [input and output regression tests](../tests/test_diagnostics.py).
