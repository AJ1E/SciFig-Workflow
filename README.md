# SciFig Workflow (OpenSciFig 4.0)

Plan, draw, audit, and manuscript-verify publication-grade scientific figures at the exact size readers will see.

**English** | [简体中文](README.zh-CN.md)

[First figure](#first-figure) · [OpenSciFig 4.0 workflow](docs/workflow_v4.md) · [Use your CSV](docs/tutorial.md) · [Gallery](docs/gallery.md) · [Before and after](docs/comparison.md) · [Submission checks](docs/journals.md)

[![Paired responses, mean learning curve with a standard deviation band, and seasonal water temperature anomalies.](assets/cover.png)](docs/gallery.md)

## What is new in OpenSciFig 4.0

Real manuscript delivery often fails even when vector exports pass technical preflight: figures carry too many claims, leak internal run IDs, shrink below readable font size in A4/column widths, or omit failure cases. OpenSciFig 4.0 adds seven domain-general upgrades across ML/CV/AI, Systems, Algorithms, Numerical Computing, Control, Optimization, Statistics, Signal Processing, and Robotics — while staying 100% offline-capable and backward compatible with `v0.3.0`:

1. **Research-first figure planning (`plan`)**: 12-field `FigurePlan`, deterministic routing across figure / caption / prose / three-line table / supplement, and paper-wide `PaperStyleContract`.
2. **Information-overload inspector & safe reflow**: 40+ live-canvas metrics across 8 calibrated profiles, a 13-point anti-false-positive gate protecting coherent high-density small multiples, and data-invariant safe reflow.
3. **26-type task selector, vector schematics & booktabs three-line tables (`select`, `schematic`)**: 18 empirical plot kinds (`plot --kind`), 6 deterministic vector schematics, and publication three-line tables.
4. **Evidence-backed academic visual system**: 7 venue/discipline styles (`ml_conference`, `ieee_tech`, `math_theory`, `systems_eval`, `nature_stats`, `zh_course_paper`, `zh_thesis`) plus pure-Python Machado CVD/grayscale simulation and WCAG 2 / APCA / Oklab checks.
5. **Real Word & LaTeX manuscript placement verification (`placement`, `placement-verify`)**: OOXML `.docx` width reader, LaTeX width resolver, Chinese A4 `146.5 mm` and IEEE/ACM/Nature/ML profiles, and live Word COM + TeX Live (`shell_escape=False`) page verification.
6. **Scientific correctness audit & 100-point rubric (`science-audit`)**: `S01`–`S12` checks with honest `unverified`/`manual` boundaries, weighted 100-point scoring, and 7 hard-fail scientific veto gates (`V01`–`V07`).
7. **Multi-design structural candidates & swap-consistent blind review (`candidates`, `blind-review`)**: 2–3 structurally distinct designs (rejecting mere recoloring) and metadata-stripped `orig`/`swap` blind review packets.

See the complete [OpenSciFig 4.0 Workflow Guide](docs/workflow_v4.md).

## First figure

With Python 3.11+ in a [fresh virtual environment](docs/install.md), run

```sh
git clone --branch v4.0.0 https://github.com/AJ1E/SciFig-Workflow.git
cd SciFig-Workflow
python -m pip install .
scifig-workflow gallery --case paired --out figures
```

Open [the result](gallery/paired/figure.png) or look in `figures/paired/` for PDF, editable and outlined SVG, PNG, the input table and a manifest. No data download, account, AI service or TeX installation is needed to draw.

## Run the unified 4.0 pipeline on your CSV

Start with [ten rows](src/scifig_workflow/sample.csv) and run `fast`, `standard`, `strict`, or `submission` mode — or call individual stages directly:

```sh
scifig-workflow sample example.csv
scifig-workflow plan init --question "Compare sensor temperature trajectories across sites" --out figure.plan.json
scifig-workflow select example.csv --purpose comparison
scifig-workflow run example.csv --x minute --y temperature_C --group site --mode standard --width-mm 146.5 --theme zh_course_paper --out out-v4
scifig-workflow placement out-v4/figure.pdf --profile chinese_a4_146_5
```

Legacy commands remain fully supported (`recommend`, `diagnose`, `plot`, `verify`, `check`, `gallery`). Generic CSV plotting supports 18 chart kinds (`line`, `scatter`, `grouped_bar`, `point_interval`, `box`, `violin`, `heatmap`, `error_band`, `confusion`, `sensitivity`, `ablation`, `tradeoff`, `multi_panel`, `cleveland_dot`, `forest`, `ecdf`, `histogram`, `time_series`), categorical and ISO-8601 datetime axes, `--facet`, and explicit `--stat sd|sem|iqr|minmax`. [Change labels, chart kinds, groups and intervals](docs/tutorial.md) · [Interpret the checks](docs/checks.md) · [Troubleshooting](docs/faq.md)

## Real 4.0 redesign & manuscript placement (146.5 mm A4 synthetic benchmark)

On identical seeded 50-trial synthetic benchmark data (`seed=42`) placed at `146.5 mm` A4 textwidth, OpenSciFig 4.0 splits overloaded dashboard clutter into a focused focal figure (plotting exact empirical medians and Q25–Q75 quartiles) plus a companion booktabs three-line table:

| Before (overloaded dashboard at 146.5 mm) | After (OpenSciFig 4.0 focused figure at 146.5 mm) |
| :--- | :--- |
| [![Overloaded 8-solver figure with internal IDs, repeated legends, and cramped labels](assets/v4/before_overloaded_146mm.png)](docs/workflow_v4.md) | [![Focused 4-solver figure with IQR bands, separated DNC strip, and dual-channel shared legend](assets/v4/after_focused_146mm.png)](docs/workflow_v4.md) |

| Real Word 2024 A4 (146.5 mm) page verification | Real TeX Live XeLaTeX A4 (146.5 mm) page verification |
| :--- | :--- |
| [![Native Word 2024 PDF export verifying pure-vector embedding and Chinese A4 layout](assets/v4/word_a4_146mm_preview.png)](docs/workflow_v4.md) | [![TeX Live XeLaTeX PDF render verifying 146.5 mm placement and font embedding](assets/v4/latex_a4_146mm_preview.png)](docs/workflow_v4.md) |

## Find a figure

These [21 worked examples](docs/gallery.md) use deterministic synthetic data. Each page links to the table, plotting code and downloadable files.

| [Learning across eight trials](docs/cases/band.md) | [Seasonal temperature anomalies](docs/cases/heatmaps.md) |
| :--- | :--- |
| [![Individual curves, mean and sample standard deviation](gallery/band/thumb.png)](docs/cases/band.md) | [![Two sites share a −3 to +3 °C color scale](gallery/heatmaps/thumb.png)](docs/cases/heatmaps.md) |

| [How large is the difference?](docs/cases/intervals.md) | [Who changed direction?](docs/cases/paired.md) |
| :--- | :--- |
| [![Differences in event rates with 95% confidence intervals](gallery/intervals/thumb.png)](docs/cases/intervals.md) | [![Ten response times fall and two rise](gallery/paired/thumb.png)](docs/cases/paired.md) |

| [When navigation gets noisy](docs/cases/kalman.md) | [Does a straight line fit?](docs/cases/residuals.md) |
| :--- | :--- |
| [![Fixed and adaptive filters during a noisy interval](gallery/kalman/thumb.png)](docs/cases/kalman.md) | [![An arch in the residuals suggests curvature](gallery/residuals/thumb.png)](docs/cases/residuals.md) |

| [Do the gauges agree?](docs/cases/agreement.md) | [How do riders rate transit?](docs/cases/survey.md) |
| :--- | :--- |
| [![Differences between pressure gauges and limits of agreement](gallery/agreement/thumb.png)](docs/cases/agreement.md) | [![Five rating shares centered on neutral responses](gallery/survey/thumb.png)](docs/cases/survey.md) |

## Same observations, different questions

| Matplotlib baseline | SciFig redraw |
| :--- | :--- |
| [![Twelve connected pairs in one color](assets/paired-before.png)](gallery/paired/baseline.png) | [![Triangles mark the two participants who slowed down](gallery/paired/thumb.png)](gallery/paired/figure.png) |

Both show all 24 observations on identical axes. Both connect each pair. Orange triangles highlight the **two of twelve** participants who got slower. In the [interval example](docs/comparison.md), the redraw adds six numerical estimates and bounds for precise lookup. These are four controlled reconstructions on synthetic inputs. No historical adoption claim is implied.

| Read from the axis | Look up the endpoints |
| :--- | :--- |
| [![Six differences in event rates with intervals](assets/intervals-before.png)](gallery/intervals/baseline.png) | [![An estimate and both endpoints in percentage points for each row](gallery/intervals/thumb.png)](gallery/intervals/figure.png) |

[All four redraws](docs/comparison.md) · [Single-column legends across versions](docs/styles.md) · [Type size in a manuscript](docs/placement.md)

## Go further

- Read the [OpenSciFig 4.0 workflow guide](docs/workflow_v4.md), [research behind the choices](docs/research.md), [upstream tools and licenses](docs/upstream.md) and [validation benchmarks](docs/validation.md).
- Rebuild all gallery cases with `scifig-workflow gallery --out figures`, or run the reproducible 12-class 4.0 benchmark via `python tools/benchmark_v4.py --out out-bench`.
- For 48 additional templates, 11 themes, 32 SVG primitives, offline Typst/CeTZ schematics, and the academic document engine (Word Native COM, TeX Live LaTeX, `scifig-classic placement-verify`, OMML equations, three-line tables, citations, PDF layout review, 9 bundled generic profiles + private user profile overlay outside Git) see [Classic](classic/README.md).
- All [23 unified Agent skills](skills/README.md) (15 visualization + 8 academic document) cover planning, statistical checks, design, blind review and typesetting. No assistant is required.
- Use `scifig-sync status`, `scifig-sync doctor` and `scifig-sync publish-check` for single-repository environment diagnostics and release safety checks.
- Python 3.11+ on Windows and Linux is the CI target. Avoid installing the unrelated PyPI project named `scifig`. Check [release scope](docs/scope.md) and [CHANGELOG](CHANGELOG.md) before migrating.
- Automated checks cannot establish independence, validate experimental claims, replace visual inspection or guarantee journal acceptance. Keep private data, institutional templates and identifying labels outside Git (for example in `%LOCALAPPDATA%/SciFig/` or `~/.config/scifig/`).

## Cite and contribute

Use the [citation metadata](CITATION.cff) and record your release tag. [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Contribution guide](CONTRIBUTING.md) · [Report a problem](https://github.com/AJ1E/SciFig-Workflow/issues/new/choose)
