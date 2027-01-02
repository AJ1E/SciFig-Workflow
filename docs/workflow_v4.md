# OpenSciFig 4.0 Research Figure Workflow

[Home](../README.md) · [Tutorial](tutorial.md) · [Checks](checks.md) · [Research](research.md) · [简体中文](workflow_v4.zh-CN.md)

OpenSciFig 4.0 (`scifig-workflow 4.0.0` and `scifig-workflow-classic 4.0.0`) expands the deterministic CSV renderer and technical preflight checks into a full research-communication workflow: figure planning, information-overload diagnosis, task-based chart and table selection, evidence-backed academic visual styles, real Word and LaTeX manuscript placement checks, scientific/statistical auditing with a 100-point internal rubric, and anonymized multi-design blind review.

Every deterministic step runs offline with zero online LLM calls and preserves full backward compatibility with `v0.3.0` commands (`gallery`, `plot`, `recommend`, `diagnose`, `verify`, `check`, `sample`, `list`) and manifest schema v2.

## Execution modes and configuration

The unified entry point `scifig-workflow run` supports four execution modes:

| Mode | Deterministic render & audit | Density + science + CVD + placement | Structural candidates + blind packet | Typical use |
| --- | --- | --- | --- | --- |
| `fast` | Yes | Off | Off | Rapid exploratory iteration without overhead |
| `standard` | Yes | Yes | Off | Everyday paper figures with offline QA |
| `strict` | Yes | Yes | Yes (2–3 designs + blind packet) | Complex comparisons needing design review |
| `submission` | Yes | Yes (submission readiness) | Yes (2–3 designs + blind packet) | Pre-submission gate + manuscript verification |

```sh
scifig-workflow sample bench.csv
scifig-workflow run bench.csv --x minute --y temperature_C --group site --mode standard --width-mm 146.5 --theme zh_course_paper --question "Compare sensor temperature trajectories across sites" --out out-std
scifig-workflow run bench.csv --x minute --y temperature_C --group site --mode strict --width-mm 88.9 --theme ieee_tech --out out-strict
```

Pass `--config workflow.json` to enable or disable individual checks (`density`, `science_audit`, `cvd_previews`, `placement`, `candidates`, `blind_review`, `safe_reflow`) or override `density_profile` and `theme`.

> **Honest verification boundary:** Running offline never marks human or vision-model checks as passed. When no visual review response is supplied, `visual_review_status` stays `pending_visual_review` and `submission_eligible` stays `false`.

## 1. Research-first figure planning (`plan`)

Before drawing, `scifig-workflow plan` records a 12-field `FigurePlan` (purpose, main claim, evidence, comparison, variables, experimental conditions, uncertainty, target audience, publication target, key takeaway, caption plan, data provenance) and deterministically routes content across figure, caption, body text, three-line table, and supplement.

```sh
scifig-workflow plan init --question "Compare solver latency and success rate across horizons" --out figure.plan.json
scifig-workflow plan validate figure.plan.json --readiness draft
scifig-workflow plan route figure.plan.json
```

- **One primary research question per figure** is the default rule. Multi-panel figures are encouraged when all panels jointly support one coherent claim, and flagged for splitting when multiple independent claims are mixed into one canvas.
- **Paper-wide style contract** (`PaperStyleContract` in `scifig_workflow.planning`) locks algorithm colors, variable symbols, baseline linestyles, and metric units across all figures in the same manuscript.

## 2. Information-overload detection and safe reflow

`inspect_density` measures over 40 live-figure indicators on the rendered Agg canvas, including panel count, series count per panel, repeated legends, undefined abbreviations, leaked internal experiment IDs (for example `exp_01`, `cfg_a2`, `run_v3`), CJK-aware text area, decimal precision noise, mixed unrelated metric families, panel-label ordering, and width-scaled effective font size.

- **Severity tiers**: `error`, `warning`, and `suggestion`, backed by 8 calibrated heuristic profiles (`default`, `single_column`, `double_column`, `systems_dense`, `chinese_a4_146_5`, `nature`, `ieee`, `ml_conference`). Every profile is explicitly tagged `calibration_status: "engineering_heuristic"` rather than claiming official venue law.
- **Anti-false-positive gate for high-density small multiples**: Coherent multi-panel matrices (such as 3×4 systems benchmarks sharing one legend, consistent encodings, outer-edge axis labels, ordered panel tags, and legible placed fonts) pass with zero false-positive overcrowding errors.
- **Safe vs. semantic refactors**: `apply_safe_reflow` only performs non-semantic layout adjustments (consolidating identical legends, moving overlapping legends outside data regions, resizing to target width) and verifies bit-for-bit plotted data invariance. Splitting figures, moving exact values to a three-line table, or changing chart families are emitted as explicit user-confirmed proposals.

## 3. Task-based chart selection, schematics, and three-line tables (`select`, `schematic`)

`scifig-workflow select` ranks candidates from a 26-type catalog covering empirical plots (`line`, `scatter`, `grouped_bar`, `cleveland_dot`, `forest`, `box`, `violin`, `ecdf`, `histogram`, `error_band`, `point_interval`, `heatmap`, `confusion`, `ablation`, `tradeoff`, `log_curve`, `sensitivity`, `time_series`, `multi_panel`), six deterministic vector schematics (`algorithm_flow`, `network_diagram`, `neural_arch`, `control_block`, `system_arch`, `math_geometry`), and publication `three_line_table`.

```sh
scifig-workflow select bench.csv --purpose comparison
scifig-workflow select --purpose control_block
```

- When exact multi-metric lookup is the primary reader task, the selector proactively recommends a booktabs three-line table (1.5 pt top/bottom, 0.75 pt midrule, exporting PDF/SVG/PNG + LaTeX `table.tex` + Markdown + CSV).
- Decorative 3D bars, drop shadows, glossy gradients, and executive-dashboard clutter are explicitly rejected.

## 4. Academic visual system and accessibility

Seven evidence-backed academic styles (`ml_conference`, `ieee_tech`, `math_theory`, `systems_eval`, `nature_stats`, `zh_course_paper`, `zh_thesis`) define coordinated typography, stroke hierarchy, marker sets, spacing, and dual-channel encodings (color + linestyle + marker) rather than mere palette swaps.

- `simulate_cvd_and_grayscale` renders pure-Python Machado 2009 protanomaly, deuteranomaly, tritanomaly, and BT.709 grayscale previews without extra runtime dependencies.
- `audit_accessibility` checks WCAG 2 contrast, APCA Lc, Oklab pairwise separation under CVD and grayscale, and redundant non-color channels on live figure artists.

## 5. Real Word and LaTeX manuscript placement verification (`placement`, `placement-verify`)

```sh
scifig-workflow placement out-std/figure.pdf --profile chinese_a4_146_5
scifig-workflow placement out-std/figure.pdf --latex-expr "0.95\linewidth" --profile ieee_double
```

Passing `--latex-expr` with a nonexistent figure path resolves only the target width math without inspecting a figure; always point to the exported PDF/SVG/PNG for a placement audit.

- Reads real `.docx` page width, margins, and column geometry directly from OOXML (`w:sectPr`) and resolves LaTeX `\linewidth`, `\columnwidth`, `\textwidth`, and TeX units (`mm`, `cm`, `in`, `pt`, `bp`).
- Built-in profiles cover Chinese A4 `146.5 mm` course/thesis textwidth, IEEE (`88.9 / 181.9 mm`), ACM (`84.6 / 177.8 mm`), Nature (`89 / 120 / 183 mm`), NeurIPS/ICLR (`139.7 mm`), ICML, CVPR, and SIAM.
- With Classic installed (`scifig-classic placement-verify`), inserts the figure into a real copy-only `.docx` (exported via isolated `WordCOMSession` on Windows) or `.tex` document (compiled via TeX Live with `shell_escape=False`), renders manuscript pages via PyMuPDF, and checks font embedding, CJK glyph coverage, unintended rasterization, clipping, and figure–caption splits. Missing Word COM or TeX Live reports `status: "unverified"` honestly.

| Real Word 2024 A4 (146.5 mm) preview | Real TeX Live XeLaTeX A4 (146.5 mm) preview |
| :--- | :--- |
| [![Word 2024 native PDF export of focused figure embedded in Chinese A4 146.5 mm body text](../assets/v4/word_a4_146mm_preview.png)](../assets/v4/word_a4_146mm_preview.png) | [![XeLaTeX PDF render of focused figure embedded in 146.5 mm body text](../assets/v4/latex_a4_146mm_preview.png)](../assets/v4/latex_a4_146mm_preview.png) |

## 6. Scientific correctness audit, 100-point rubric, and veto gates (`science-audit`)

`audit_science` runs 12 explicit checks (`S01`–`S12`): source-vs-plotted consistency, sample size & unit-of-analysis, denominator consistency, estimator disclosure, uncertainty definition, pairing integrity, failure-sample omission, timing-scope comparability, percent vs. percentage-point clarity, axis/baseline/log/normalization sanity, causal-claim boundary, and caption–prose–figure consistency.

Items that cannot be verified from available inputs remain `unverified` or `manual` — never auto-passed.

### Internal 100-point rubric and veto gates

| Category | Max Points | Tier Thresholds |
| --- | :---: | :--- |
| Data & scientific correctness | 20 | **95–100**: Exemplary |
| Scientific narrative & argumentation | 15 | **90–94**: Excellent |
| Information density & cognitive load | 15 | **85–89**: Good (refine) |
| Chart type suitability | 10 | **80–84**: Acceptable (major revision) |
| Visual hierarchy & academic aesthetics | 10 | **< 80**: Redesign |
| Final placement legibility | 10 | |
| Typography & math conventions | 5 | **Hard-fail Scientific Vetoes (`V01`–`V07`)**: |
| Color & accessibility | 5 | Data error, statistical distortion, wrong conclusion, |
| Caption & context | 5 | omitted failures, unreadable text (< 5 pt), |
| Reproducibility & engineering quality | 5 | figure–text mismatch, or unlicensed assets. |

Any triggered veto forces `submission_eligible = false` regardless of aesthetic score.

## 7. Multi-design candidates and swap-consistent blind review (`candidates`, `blind-review`)

```sh
scifig-workflow candidates bench.csv --x minute --y temperature_C --group site --out cand-out
```

- `generate_candidates` builds 2–3 structurally distinct designs (for example, direct overlay vs. faceted small multiples vs. focal summary + companion three-line table) and verifies distinct `structural_fingerprint` hashes that ignore color/theme changes so recolored clones are rejected.
- `prepare_blind_review` strips PNG metadata, renders equal-physical-width `orig` and `swap` side-by-side sheets, separates `coordinator/sealed_key.json` from `reviewer/`, and records 9 structured reader comprehension checks without fabricating reading-time seconds.
- `summarize_blind_review` rejects responses where `image_inspected != true`, flags left/right position bias, preserves ties as `inconclusive_tie` (`passed: false`), and records reviewer model disclosures.

## Before / After benchmark showcase (146.5 mm synthetic study)

All benchmark figures use deterministic synthetic data generated by [benchmark_v4.py](../tools/benchmark_v4.py) (including an exported 50-trial Monte Carlo synthetic dataset at `seed=42`, from which exact medians, empirical Q25–Q75 quartiles, and convergence counts are computed), covering 12 research chart classes, 9 failure traps, a 3×4 coherent high-density positive control (`0` false positives), and a controlled 146.5 mm layout redesign:

| Before (overloaded 8-solver dashboard) | After (OpenSciFig 4.0 focused figure at 146.5 mm) |
| :--- | :--- |
| [![Overloaded 8-solver figure with internal IDs, repeated legends, linear crowding, and clipped small font at 146.5 mm](../assets/v4/before_overloaded_146mm.png)](../assets/v4/before_overloaded_146mm.png) | [![Focused 4-solver figure with IQR bands, separated DNC failure band, dual-channel shared legend, and 7+ pt placed typography](../assets/v4/after_focused_146mm.png)](../assets/v4/after_focused_146mm.png) |

Exact metrics for all 8 solvers move cleanly to the companion booktabs three-line table, while grayscale simulation confirms non-color separability:

| Companion booktabs three-line table (all 8 solvers) | Grayscale print check |
| :--- | :--- |
| [![Booktabs three-line table listing all 8 solvers including DNC onset at N=50 and N=60](../assets/v4/after_companion_table_146mm.png)](../assets/v4/after_companion_table_146mm.png) | [![Grayscale preview confirming curve separation via linestyle and marker encoding](../assets/v4/after_grayscale_check.png)](../assets/v4/after_grayscale_check.png) |
