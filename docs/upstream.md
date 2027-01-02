# Which tools does SciFig actually use?

[Home](../README.md) · [Style comparison](styles.md) · [Classic](../classic/README.md) · [简体中文](upstream.zh-CN.md)

For a CSV plot, install [Workflow](../pyproject.toml). Its four direct runtime dependencies are listed first. For a Bode plot or an editable diagram, see the separate [Classic package](../classic/pyproject.toml). For comparisons, use the [measurement environment](../tools/style-requirements.txt). Each has a different dependency list.

[Workflow](#core) · [Measured comparisons](#styles) · [Classic](#classic) · [External programs](#diagrams) · [Design references](#references) · [Other tools](#alternatives) · [Verification](#verification)

**Checked 2026-12-31.** Dates show a PyPI file upload or a published release. ↑ marks a repository push as of this review, paired with a pinned source snapshot. A push may concern a different branch. Activity does not guarantee future support. Version links identify what was examined. For actual runtime versions, consult the manifest or measurement record. Check the license for the exact distribution, fonts and assets you use.

<a id="core"></a>

## The CSV renderer and file checks

The [heatmap manifest](../gallery/heatmaps/manifest.json) records these four versions. The [checks](checks.md) describe which problems still require a reader.

| Source and date | License | SciFig evidence | When to use it and what to check |
| --- | --- | --- | --- |
| [Matplotlib 3.11.2](https://pypi.org/project/matplotlib/3.11.2/) · 2026-09-11 | Matplotlib, PSF-based | **Required** [workflow.py](../src/scifig_workflow/workflow.py) → [audit.py](../src/scifig_workflow/audit.py) | Agg measures legend boxes after drawing. Constrained layout can still leave an unbroken label outside the page. |
| [NumPy 2.6.0](https://pypi.org/project/numpy/2.6.0/) · 2026-12-28 | BSD-3-Clause, 0BSD, MIT, CC0-1.0 | **Required** [cases.py](../src/scifig_workflow/cases.py) · [test_recompute.py](../tests/test_recompute.py) | Arrays and seeded examples support checks against the plotted values. Verify the sampling unit before interpreting a band. |
| [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/) · 2026-10-16 | MIT-CMU | **Required** [audit.py](../src/scifig_workflow/audit.py) · `_png` | Reads pixel dimensions and resolution metadata. A DPI tag cannot restore missing detail. |
| [pypdf 7.4.2](https://pypi.org/project/pypdf/7.4.2/) · 2026-12-19 | BSD-3-Clause | **Required** [audit.py](../src/scifig_workflow/audit.py) · `_pdf_content` | Reads PDF objects and transforms to inspect fonts and placed images. Check the rendered page separately. |

<a id="styles"></a>

## Which differences were measured?

**Measured** marks calls by the comparison script. **External** marks an available command path without a verified run here. The [script](../tools/style_benchmark.py) compares the same labels and the same 144 heatmap cells. See [inputs, commands and limitations](styles.md). The Classic options below are separate uses. Its style stack was outside this comparison.

| Source and date | License | SciFig evidence | When to use it and what to check |
| --- | --- | --- | --- |
| [SciencePlots 2.2.2](https://pypi.org/project/SciencePlots/2.2.2/) · 2026-06-23 | MIT | **Measured + Classic Optional** [style_benchmark.py](../tools/style_benchmark.py) · [styles.py](../classic/src/scifig/styles.py) | Stack `science` and `no-latex` for TeX-free styling. Classic’s `scienceplots_base=True` applies them before local overrides. The preset leaves column count to the caller. |
| [tueplots 0.2.6](https://pypi.org/project/tueplots/0.2.6/) · 2026-11-02 | MIT | **Measured** [style_benchmark.py](../tools/style_benchmark.py) · `neurips2024(usetex=False)` | Useful for venue-sized plots. The test fixes family and dimensions, leaving a 7 pt legend. Check the venue’s current minimum. |
| [CMasher 1.9.4](https://pypi.org/project/cmasher/1.9.4/) · 2026-10-09 | BSD-3-Clause | **Measured** [style_benchmark.py](../tools/style_benchmark.py) · `fusion_r` | A diverging scale with a bright midpoint. The white grid can hide values near zero. Workflow retains its own `anomaly` scale. |
| [colorspacious 1.1.2](https://pypi.org/project/colorspacious/1.1.2/) · 2018-04-08 | MIT | **Measured + Classic Required** [style_benchmark.py](../tools/style_benchmark.py) · [colors.py](../classic/src/scifig/colors.py) | `cspace_convert` measures CAM02-UCS steps. Classic calls `machado_et_al_2009_matrix` for color vision previews. The old release warrants a compatibility check. A preview cannot certify accessibility. |

**Legend fit.** At 65 mm with three columns, Matplotlib and SciencePlots overhung by 18.91 mm and tueplots by 2.98 mm. One column fit all three settings. Workflow 0.2.0 used [measured text widths](../src/scifig_workflow/workflow.py) to select one column, versus three and 18.91 mm overhang in 0.1.0. Stacking consumes vertical space. The presets themselves did not choose the column count.

**Color spacing.** Across 60 steps from −3 to +3 °C, the coefficient of variation of perceptual distances was 0.0588 for `fusion_r`, 0.1369 for `anomaly` and 0.2359 for `RdBu_r`. Lower means more even steps for this grid. Map resolution and lightness range differ. This does not measure print legibility.

<a id="classic"></a>

## Classic plotting and analysis

Numbers link to template code. Required means the [Classic installer](../classic/pyproject.toml) requests the package even if you never select that template. Optional palette providers need the `palettes` extra or a separate install. These rows focus on plotting decisions.

| Source and date | License | SciFig evidence | When to use it and what to check |
| --- | --- | --- | --- |
| [cmcrameri 2.0.2](https://pypi.org/project/cmcrameri/2.0.2/) · 2026-12-01 | [MIT](https://github.com/callumrollo/cmcrameri/blob/5e4853d6ea536810965d900d512598aa4c706307/LICENSE.txt) | **Required** [34](../classic/src/scifig/resources/templates/federated_learning/34_fl_non_iid_heatmap/template.py) · [colors.py](../classic/src/scifig/colors.py) | Client counts use `cmc.batlow` with shared limits. Import failure selects `viridis`, so a finished image alone cannot identify the map. The package license names both maps and scripts. |
| [colorcet 3.2.1](https://pypi.org/project/colorcet/3.2.1/) · 2026-04-28 | [CC BY 4.0](https://github.com/holoviz/colorcet/blob/076eb84bf86c222cdac830073990f1a08c99778b/LICENSE.txt) | **Optional** [colors.py](../classic/src/scifig/colors.py) · [colors.yaml](../classic/src/scifig/resources/config/colors.yaml) | For configured `cet_*` continuous maps, the resolver looks up `cc.cm`. No such default entry ships here. Check the returned object and attribution terms. |
| [tol-colors 2.2.0](https://pypi.org/project/tol-colors/2.2.0/) · 2026-01-12 | BSD-3-Clause | **Optional** [colors.py](../classic/src/scifig/colors.py) · `get_tol_palette` | Resolve `tol.bright` for separate groups at runtime. Missing providers or a mismatched palette kind can raise an error. Use a second cue such as marker shape. |
| [adjustText 1.4.0](https://pypi.org/project/adjustText/1.4.0/) · 2026-06-08 | MIT | **Required** [23](../classic/src/scifig/resources/templates/machine_learning/23_perf_vs_compute/template.py) · `adjust_text` | Repels model labels on the latency–accuracy plot. The template seeds the random generator and uses fixed offsets on failure. Inspect labels after resizing. |
| [python-control · control 0.10.2](https://pypi.org/project/control/0.10.2/) · 2025-07-05 | BSD-3-Clause | **Required** [44](../classic/src/scifig/resources/templates/control/44_bode_nyquist_control/template.py) → [control_viz.py](../classic/src/scifig/domains/control_viz.py) · [45](../classic/src/scifig/resources/templates/control/45_state_space_phase/template.py) | Bode and Nyquist plots use `frequency_response` and `margin`. Template 44 takes the frequency grid from the CSV and builds the systems in code. Edit the models for your plant. |
| [SciPy 1.18.1](https://pypi.org/project/scipy/1.18.1/) · 2026-08-21 | BSD-3-Clause + bundled notices | **Required** [10](../classic/src/scifig/resources/templates/statistics/10_raincloud_summary/template.py) · [kalman.py](../classic/src/scifig/domains/kalman.py) | Density estimates and chi-square bounds serve different tasks. Check bandwidth for a raincloud plot and degrees of freedom for consistency bounds. |
| [pandas 3.1.2](https://pypi.org/project/pandas/3.1.2/) · 2026-11-30 | BSD-3-Clause | **Required** [24](../classic/src/scifig/resources/templates/machine_learning/24_multi_seed_rliable/template.py) · `pivot_table` | Creates seed × task matrices. Duplicate scores for the same cell are averaged before resampling. Check duplicates first. |
| [seaborn 0.13.2](https://pypi.org/project/seaborn/0.13.2/) · 2024-01-25 | BSD-3-Clause | **Required** [09](../classic/src/scifig/resources/templates/statistics/09_violin/template.py) · `sns.violinplot` | Compares distribution shapes. Density smoothing can suggest structure in small samples. Compare the observed points. |

<a id="diagrams"></a>

## External renderers and PDF inspection

Classic’s [diagram dispatcher](../classic/src/scifig/backends/diagram.py) selects a compiler by extension. The DOT, Draw.io and D2 routes feed SVG into `compile_svg`, which requires Inkscape. Typst takes a separate route through PDF. The [architecture examples](../classic/src/scifig/resources/templates/architecture/) draw in Matplotlib. Editing a companion file does not update that code.

| Source and date | License | SciFig evidence | When to use it and what to check |
| --- | --- | --- | --- |
| [Graphviz 16.1.3](https://gitlab.com/graphviz/graphviz/-/releases/16.1.3) · 2026-12-06 | [EPL-2.0](https://graphviz.org/license/) | **External** [diagram.py](../classic/src/scifig/backends/diagram.py) · [36](../classic/src/scifig/resources/templates/architecture/36_algorithm_flowchart/template.py) · [39](../classic/src/scifig/resources/templates/architecture/39_kalman_predict_update/template.py) | The `dot` executable lays out directed graphs. Keep the two DOT sources for editing. Check routing after changing the layout engine or fonts. |
| [Draw.io Desktop 33.0.9](https://github.com/jgraph/drawio-desktop/releases/tag/v33.0.9) · 2026-12-24 | [GPLv3](https://github.com/jgraph/drawio-desktop/blob/v33.0.9/LICENSE) | **External** [diagram.py](../classic/src/scifig/backends/diagram.py) · `_compile_drawio` | Five XML files accompany templates 36–40. Use the desktop CLI to export edited diagrams. The cited license covers the desktop project. Check imported shapes separately. |
| [D2 0.12.2](https://github.com/d2lang/d2/releases/tag/v0.12.2) · 2026-12-30 | MPL-2.0 | **External** [d2_backend.py](../classic/src/scifig/backends/d2_backend.py) → [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) | Use ELK or Dagre to lay out a supplied system diagram. SVG normalization can change text metrics. Check connectors at final size. |
| [Inkscape 1.4.4](https://inkscape.org/release/inkscape-1.4.4/) · 2026-05-06 | [GPLv2](https://inkscape.org/about/license/) | **External** [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) · [export.py](../classic/src/scifig/export.py) | Convert SVG to PDF or paths. Preserve editable text before outlining. The optional figure export records `inkscape_used` as `inkscape_pdf` in metadata. |
| [Typst 0.15.1](https://github.com/typst/typst/releases/tag/v0.15.1) · 2026-07-17 | Apache-2.0 | **External** [typst_backend.py](../classic/src/scifig/backends/typst_backend.py) · `compile_typst` | For math-heavy diagrams, compile supplied `.typ` and inspect the PDF with PyMuPDF. Resolve fonts and package imports before an offline run. |
| [CeTZ 0.5.3](https://typst.app/universe/package/cetz/0.5.3/) · 2026-10-21 | LGPL-3.0-or-later | **Cache probe** [typst_backend.py](../classic/src/scifig/backends/typst_backend.py) · `probe_typst_packages` | Provides coordinate drawing in Typst. The probe looks for 0.5.3. Use requires a source import and an available package. No CeTZ library ships here. |
| [PyMuPDF 2.3](https://pypi.org/project/pymupdf/2.3/) · 2026-12-18 | [AGPLv3 or commercial](https://artifex.com/licensing/) | **Optional** [pdf_preflight.py](../classic/src/scifig/preflight/pdf_preflight.py) · [typst_backend.py](../classic/src/scifig/backends/typst_backend.py) | Classic’s `pdf` extra enables page and image inspection. Consider licensing before distribution or network deployment. Workflow PDF checks use pypdf. |
| [Poppler 26.12.0](https://gitlab.freedesktop.org/poppler/poppler/-/tree/poppler-26.12.0) · 2026-12-03 | [GPLv2](https://gitlab.freedesktop.org/poppler/poppler/-/raw/poppler-26.12.0/COPYING) | **External** [pdf_preflight.py](../classic/src/scifig/preflight/pdf_preflight.py) · [pdf_review.py](../classic/src/scifig/documents/pdf_review.py) | When available, `pdffonts` and `pdfimages -list` cross-check PDF contents. `pdftoppm` is a page-render fallback. Missing executables reduce the checks available. |
| [poppler-windows 26.09.0-0](https://github.com/oschwartz10612/poppler-windows/releases/tag/v26.09.0-0) · 2026-09-15 | MIT for packaging | **Discovery** [pdf_preflight.py](../classic/src/scifig/preflight/pdf_preflight.py) · `find_poppler_tool` | Classic searches PATH and then the WinGet directories matching `oschwartz10612.Poppler*`. It does not select a particular build. The packaging license does not cover every binary. |
| [TeX Live 2026](https://www.tug.org/texlive/) · 2026-03-01 | [By component](https://www.tug.org/texlive/copying.html) | **External** [latex_engine.py](../classic/src/scifig/documents/latex_engine.py) · `compile_latex` | Experimental document build using `latexmk` or explicit engine passes. A working TeX installation, fonts and packages are separate requirements. |
| [MiKTeX 26.5](https://github.com/MiKTeX/miktex/releases/tag/26.5) · 2026-05-14 | [By component](https://miktex.org/copying) | **Listed only** [latex_engine.py](../classic/src/scifig/documents/latex_engine.py) · `resolve_tex_tool` | Another distribution for the same engines. PATH discovery can find shared commands. TeX Live root discovery does not establish MiKTeX compatibility. |

<a id="references"></a>

## References and independently implemented ideas

The links in the evidence column show the nearest SciFig feature. Reading an upstream project establishes a comparison. Similar behavior alone cannot establish where code came from. Template 24 explicitly credits rliable as inspiration.

| Source and date | License | SciFig evidence | When to use it and what to check |
| --- | --- | --- | --- |
| [rliable 3ccd9f4d](https://github.com/google-research/rliable/tree/3ccd9f4dea577a04d3d2b557f259aac08badbd81) · ↑ 2024-08-12 · archived | Apache-2.0 | **Independent** [24](../classic/src/scifig/resources/templates/machine_learning/24_multi_seed_rliable/template.py) · `stratified_bootstrap_ci` | For comparisons over seeds and tasks, the template resamples tasks and then seeds per sampled task. It computes a trimmed mean and percentile intervals locally. Check whether task resampling fits the study. No equivalence test with rliable. |
| [Scientific Visualization Book 62fa569f](https://github.com/rougier/scientific-visualization-book/tree/62fa569f30333c817c13e4dc757877c1192fd15a) · ↑ 2026-01-04 | [CC BY-NC-SA 4.0 text, BSD-2-Clause code](https://github.com/rougier/scientific-visualization-book/blob/62fa569f30333c817c13e4dc757877c1192fd15a/LICENSE.txt) | **Reference** [cases.py](../src/scifig_workflow/cases.py) · `_intervals` | Useful for direct labeling and panel design. Compare the [interval examples](comparison.md#intervals) for an independent layout. Long labels need extra width. |
| [K-Dense Scientific Agent Skills cf1d86a1](https://github.com/K-Dense-AI/scientific-agent-skills/tree/cf1d86a151032053f89089b79f24642240b754cb) · ↑ 2026-12-28 | MIT | **Reference** [skills](../skills/README.md) · [Review](research.md) | Compare how guidance is split by task. The local instructions use SciFig entry points. No K-Dense runtime or service integration is implied. |
| [PlotNeuralNet e96bc852](https://github.com/HarisIqbal88/PlotNeuralNet/tree/e96bc852189c2089dd500527a0a01a5a36e8977e) · ↑ 2023-08-21 | MIT | **Reference** [37](../classic/src/scifig/resources/templates/architecture/37_neural_network_arch/template.py) | TikZ can describe layered CNN diagrams. It requires a TeX toolchain and the repository has seen little recent activity. Template 37 draws its own fixed illustration. |
| [NN-SVG d72cf124](https://github.com/alexlenail/NN-SVG/tree/d72cf1248e15a4c48b3715cd53535153285be306) · ↑ 2026-06-02 | MIT | **Reference** [37](../classic/src/scifig/resources/templates/architecture/37_neural_network_arch/template.py) | Browser controls help explore network shapes before SVG export. Template 37 offers no interactive architecture editor or model import. |
| [FigureFirst ddd8bed5](https://github.com/FlyRanch/figurefirst/tree/ddd8bed51dd13b3562e7a9cc6a1d793a6b4f6ef3) · ↑ 2026-02-02 | MIT · [PyPI 0.0.6 BSD](https://pypi.org/project/figurefirst/0.0.6/) | **Reference** [cases.py](../src/scifig_workflow/cases.py) · [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) | Start with an SVG layout when a designer sets the panel geometry. SciFig’s SVG conversion does not bind named SVG regions to Matplotlib axes. The 2019 PyPI entry reports a different license from the source snapshot. |
| [Pylustrator b0341ee9](https://github.com/rgerum/pylustrator/tree/b0341ee96cd3d11aab62e444ad6bf8b0abb83ce2) · ↑ 2026-09-01 | GPLv3 | **Reference** [workflow.py](../src/scifig_workflow/workflow.py) · `canvas` | Useful for interactive panel adjustments recorded in Python. Review generated changes before headless rendering. Workflow uses scripted layout and has no GUI edit loop. |
| [showyourwork 6fd0ac58](https://github.com/showyourwork/showyourwork/tree/6fd0ac58ad8ff3f13aeb396e81303b5249044333) · ↑ 2026-12-28 | MIT | **Reference** [provenance.py](../src/scifig_workflow/provenance.py) · `verify` | Use a manuscript build graph to manage dependencies from data to LaTeX. SciFig checks a figure manifest and leaves article orchestration to the author. |
| [Quarto CLI aef94689](https://github.com/quarto-dev/quarto-cli/tree/aef946894558c82f83992fd814426b7b83e94b8b) · ↑ 2026-12-31 | [MIT ≥1.4](https://quarto.org/license.html) | **Reference** [provenance.py](../src/scifig_workflow/provenance.py) · [workflow.py](../src/scifig_workflow/workflow.py) | Quarto’s [execution and freeze settings](https://quarto.org/docs/projects/code-execution.html) suit notebook reports. Refresh cached output when external data changes. SciFig does not execute notebooks. |

<a id="alternatives"></a>

## Other tools you might choose

Listed only means no direct integration was found in the two package definitions, drawing paths or tests. These rows identify alternatives for specific tasks. They have no measured SciFig performance result.

| Source and date | License | SciFig evidence | When to use it and what to check |
| --- | --- | --- | --- |
| [Mermaid 13.0.0](https://github.com/mermaid-js/mermaid/releases/tag/mermaid%4013.0.0) · 2026-12-16 | MIT | **Listed only** [diagram.py](../classic/src/scifig/backends/diagram.py) | Embed sequence diagrams in compatible Markdown readers. The dispatcher has no `.mmd` compiler. Export separately before SVG processing. |
| [pytest-mpl 0.19.0](https://pypi.org/project/pytest-mpl/0.19.0/) · 2026-03-25 | BSD-2-Clause | **Listed only** [test_classic.py](../classic/tests/test_classic.py) · [test_recompute.py](../tests/test_recompute.py) | Baseline images can expose visual drift when fonts and renderers are controlled. Current checks use values, geometry and file integrity. They can miss purely visual regressions. |
| [CairoSVG 2.9.1](https://pypi.org/project/CairoSVG/2.9.1/) · 2026-09-07 | LGPL-3.0-or-later | **Listed only** [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) | Python SVG conversion requires native Cairo. Check font handling before substituting it for the Inkscape route. |
| [pycairo 1.29.2](https://pypi.org/project/pycairo/1.29.2/) · 2026-10-04 | LGPL-2.1-only OR MPL-1.1 | **Listed only** [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) | Cairo drawing primitives suit custom surfaces. This binding requires native Cairo. Neither SciFig renderer selects it. |
| [Plotly 7.3.0](https://pypi.org/project/plotly/7.3.0/) · 2026-12-23 | MIT | **Listed only** [workflow.py](../src/scifig_workflow/workflow.py) | Hover and zoom help explore dense series. Static exports lose hover-only labels. Keep units visible in the figure. |
| [Kaleido 1.5.2](https://pypi.org/project/kaleido/1.5.2/) · 2026-11-18 | MIT | **Listed only** [workflow.py](../src/scifig_workflow/workflow.py) · `save` | Exports Plotly charts to static files. This version requires a compatible Chrome installation. Workflow writes files with Matplotlib. |
| [Bokeh 3.10.2](https://pypi.org/project/bokeh/3.10.2/) · 2026-11-05 | BSD-3-Clause | **Listed only** [workflow.py](../src/scifig_workflow/workflow.py) | Linked selections suit browser dashboards. Python callbacks may require a server. The CSV command produces static files. |
| [Altair 6.4.0](https://pypi.org/project/altair/6.4.0/) · 2026-12-07 | BSD-3-Clause | **Listed only** [cases.py](../src/scifig_workflow/cases.py) | Vega-Lite specifications support declarative encodings. SciFig cases draw Matplotlib artists directly and cannot consume those specifications. |
| [plotnine 0.15.9](https://pypi.org/project/plotnine/0.15.9/) · 2026-11-03 | MIT | **Listed only** [cases.py](../src/scifig_workflow/cases.py) | A layered grammar for static plots on Matplotlib. Translating the case logic would require new layer and theme mappings. |

## OpenSciFig 4.0 dependency & license hygiene notes (checked 2027-01-02)

During the OpenSciFig 4.0 upgrade, candidate plotting, color, and figure-QA libraries were checked against upstream `LICENSE` files while keeping `scifig-workflow`'s core runtime strictly limited to four packages (`matplotlib`, `numpy`, `pillow`, `pypdf`):

- **Zero new core dependencies**: Machado 2009 CVD/grayscale simulation, Oklab color-distance checks, APCA contrast, OOXML `.docx` geometry parsing, and LaTeX width parsing are implemented in pure Python + NumPy/Pillow inside `scifig_workflow`.
- **Unused test dependency removed**: `pytest-mpl` had zero `mpl_image_compare` call sites in Classic and was removed from `classic/pyproject.toml`'s `test` extra. SciFig verifies geometry, plotted values, and file provenance rather than fragile pixel hashes.
- **License boundaries verified before reuse**: Copyleft packages (such as `pypalettes` whose upstream `LICENSE.note` declares GPL-3 despite an MIT PyPI classifier, `patchworklib` GPL-3.0, and `Tavotto` AGPL-3.0) and repositories lacking a `LICENSE` file are excluded from runtime dependencies. Optional MIT-licensed `coloraide` is tracked as a future candidate for Classic color-space utilities.

<a id="verification"></a>

## What you can verify

1. Follow the [installation guide](install.md) and [comparison procedure](styles.md) to recreate the legend and color measurements. Inspect `results.json` and the PNGs together.
2. Inspect [value checks](../tests/test_recompute.py), [file checks](../tests/test_audit.py) and [manifest tests](../tests/test_diagnostics.py). A matching digest establishes file identity for the recorded bytes. It says nothing about whether a model is appropriate.
3. In a separate environment, follow the [Classic test instructions](../classic/README.md). [Template tests](../classic/tests/test_classic.py) check 48 examples at 100 dpi, comparing hashes to each run’s own metadata and checking PNG, SVG and PDF structure. This cannot prove that every optional provider ran, that two renders look alike or that an external compiler works.
