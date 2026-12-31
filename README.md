# SciFig Workflow

Turn a CSV into an editable scientific figure and check it at the size readers will see.

**English** | [简体中文](README.zh-CN.md)

[First figure](#first-figure) · [Use your CSV](docs/tutorial.md) · [Gallery](docs/gallery.md) · [Before and after](docs/comparison.md) · [Submission checks](docs/journals.md)

[![Paired responses, mean learning curve with a standard deviation band, and seasonal water temperature anomalies.](assets/cover.png)](docs/gallery.md)

## First figure

With Python 3.11+ in a [fresh virtual environment](docs/install.md), run

```sh
git clone --branch v0.3.0 https://github.com/AJ1E/SciFig-Workflow.git
cd SciFig-Workflow
python -m pip install .
scifig-workflow gallery --case paired --out figures
```

Open [the result](gallery/paired/figure.png) or look in `figures/paired/` for PDF, editable and outlined SVG, PNG, the input table and a manifest. No data download, account, AI service or TeX installation is needed to draw.

## Try your own table

Start with [ten rows](src/scifig_workflow/sample.csv). Map column names directly. The blank temperature at minute 10 leaves a visible gap.

```sh
scifig-workflow sample example.csv
scifig-workflow recommend example.csv --x minute --y temperature_C --group site
scifig-workflow diagnose example.csv --x minute --y temperature_C --group site
scifig-workflow plot example.csv --x minute --y temperature_C --group site --xlabel "Time (min)" --ylabel "Temperature (°C)" --width-mm 88.9 --out out
scifig-workflow verify out --input example.csv
scifig-workflow check out/figure.pdf --width-mm 88.9 --profile ieee
```

Generic CSV plotting supports 13 chart kinds (`line`, `scatter`, `grouped_bar`, `point_interval`, `box`, `violin`, `heatmap`, `error_band`, `confusion`, `sensitivity`, `ablation`, `tradeoff`, `multi_panel`), categorical and ISO-8601 datetime axes, `--facet`, and explicit `--stat sd|sem|iqr|minmax`. [Change labels, chart kinds, groups and intervals](docs/tutorial.md) · [Interpret the checks](docs/checks.md) · [Troubleshooting](docs/faq.md)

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

- Explore the [research behind the choices](docs/research.md), [upstream tools and licenses](docs/upstream.md) and [validation benchmarks (120-pair audit & performance)](docs/validation.md).
- Rebuild all cases with `scifig-workflow gallery --out figures`, or build a local bilingual HTML gallery prototype with `python tools/build_site.py --out out/site`. The [Python API](docs/tutorial.md) uses the same renderer.
- For 48 additional templates, 11 themes, 32 SVG primitives, offline Typst/CeTZ schematics, and the academic document engine (Word Native COM, TeX Live LaTeX, OMML equations, three-line tables, citations, PDF layout review, 9 bundled generic profiles + private user profile overlay outside Git) see [Classic](classic/README.md).
- All [23 unified Agent skills](skills/README.md) (15 visualization + 8 academic document) cover planning, statistical checks, design, review and typesetting. No assistant is required.
- Use `scifig-sync status`, `scifig-sync doctor` and `scifig-sync publish-check` for single-repository environment diagnostics and release safety checks.
- Python 3.11+ on Windows and Linux is the CI target. Avoid installing the unrelated PyPI project named `scifig`. Check [release scope](docs/scope.md) and [CHANGELOG](CHANGELOG.md) before migrating.
- Automated checks cannot establish independence, validate experimental claims or guarantee journal acceptance. Keep private data, institutional templates and identifying labels outside Git (for example in `%LOCALAPPDATA%/SciFig/` or `~/.config/scifig/`).

## Cite and contribute

Use the [citation metadata](CITATION.cff) and record your release tag. [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Contribution guide](CONTRIBUTING.md) · [Report a problem](https://github.com/AJ1E/SciFig-Workflow/issues/new/choose)
