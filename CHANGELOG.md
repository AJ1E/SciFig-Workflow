# Changelog

All notable changes to `AJ1E/SciFig-Workflow` are documented here.

## [v4.0.0] — 2027-01-02

### OpenSciFig 4.0 — System-Wide Scientific Communication & Manuscript Verification Upgrade
Unified version bump to `4.0.0` across `scifig-workflow` and `scifig-workflow-classic` while preserving backward compatibility with all `v0.3.0` commands, APIs, and manifest schema v2.

- **Core Upgrade 1 — Research-First Figure Planning (`planning.py`, `scifig-workflow plan`)**:
  - Added 12-field `FigurePlan` schema, draft/submission validator (`validate_plan`), deterministic content router (`route_content`) separating figure / caption / prose / three-line table / supplement, and paper-wide `PaperStyleContract` with drift detection (`check_paper_contract_drift`).
- **Core Upgrade 2 — Information Overload Inspector & Safe Reflow (`density.py`)**:
  - Added live-canvas `inspect_density` measuring 40+ metrics across 8 calibrated heuristic profiles (`default`, `single_column`, `double_column`, `systems_dense`, `chinese_a4_146_5`, `nature`, `ieee`, `ml_conference`), including repeated legends, internal experiment IDs, undefined abbreviations, CJK-aware text coverage, decimal precision noise, and width-scaled effective font sizes.
  - Added a 13-point coherence exemption gate protecting legitimate high-density small-multiples matrices (zero false positives on 3×3 / 3×4 system evaluation grids).
  - Added `propose_refactors` (12 action types separating safe layout reflow from user-confirmed semantic changes) and `apply_safe_reflow` with bit-for-bit plotted data invariance verification.
- **Core Upgrade 3 — 26-Type Task Selector, Vector Schematics & Three-Line Tables (`selector.py`, `schematics.py`, `plots.py`)**:
  - Expanded generic CSV plotting (`PLOT_KINDS`) from 13 to 18 kinds (`cleveland_dot`, `forest`, `ecdf`, `histogram`, `time_series`, plus Pareto direction badges).
  - Added 26-entry `CHART_CATALOG` and deterministic `select_chart` + `check_prohibited_design` (flagging decorative 3D bars, drop shadows, glossy gradients, and executive-dashboard clutter).
  - Added deterministic pure-Matplotlib renderers for publication booktabs `three_line_table` (PDF/SVG/PNG + LaTeX + Markdown + CSV) and 6 schematic kinds (`algorithm_flow`, `network_diagram`, `neural_arch`, `control_block`, `system_arch`, `math_geometry`).
- **Core Upgrade 4 — Evidence-Backed Academic Visual System (`visual_system.py`, `themes.json`)**:
  - Added 7 academic style profiles (`ml_conference`, `ieee_tech`, `math_theory`, `systems_eval`, `nature_stats`, `zh_course_paper`, `zh_thesis`) with coordinated typography, stroke weights, and multi-channel encodings.
  - Added pure-Python Machado 2009 CVD (protanomaly, deuteranomaly, tritanomaly) and BT.709 grayscale image simulation (`simulate_cvd_and_grayscale`) plus live-artist WCAG 2 / APCA / Oklab accessibility audit (`audit_accessibility`).
- **Core Upgrade 5 — Real Word & LaTeX Placement Verification (`placement.py`, `scifig.documents.placement_verify`)**:
  - Added 14 `PLACEMENT_PROFILES` (including Chinese A4 `146.5 mm`, IEEE, ACM, Nature, NeurIPS/ICLR, ICML, CVPR, SIAM), stdlib OOXML `.docx` width reader (`read_docx_layout`), LaTeX width resolver (`resolve_latex_width`), and scaling/font/rasterization auditor (`audit_placement`).
  - Added copy-only real manuscript verification in Classic (`verify_figure_in_word` via isolated `WordCOMSession` and `verify_figure_in_latex` via TeX Live with `shell_escape=False`) exposed via `scifig-classic placement-verify`, honestly returning `status="unverified"` when Word COM or TeX Live is unavailable.
- **Core Upgrade 6 — Scientific Correctness Audit & 100-Point Rubric (`science_audit.py`)**:
  - Added `S01`–`S12` verifiable checks with honest `unverified`/`manual` boundaries, exact 100-point rubric (`20+15+15+10+10+10+5+5+5+5`), and 7 hard-fail scientific veto gates (`V01`–`V07`).
- **Core Upgrade 7 — Multi-Design Structural Candidates & Blind Review (`candidates.py`, `blind_review.py`)**:
  - Added structural candidate generation (`generate_candidates`) enforcing distinct `structural_fingerprint` digests (rejecting recolored clones) and coordinator/reviewer-split blind review packets (`prepare_blind_review`, `summarize_blind_review`) with `orig`/`swap` order-bias detection and honest `pending_visual_review` / `inconclusive_tie` states.
- **Unified Production Pipeline & Benchmarks (`pipeline.py`, `tools/benchmark_v4.py`)**:
  - Added `scifig-workflow run` supporting `fast`, `standard`, `strict`, and `submission` modes plus JSON config overrides, alongside new CLI subcommands (`plan`, `select`, `science-audit`, `placement`, `candidates`, `blind-review`, `schematic`) and expanded `scifig-sync doctor` font/v4 diagnostics.
  - Added reproducible 12-class benchmark, 9 failure traps, P01 3×4 high-density positive control, and 146.5 mm Before/After + real Word/LaTeX showcase (`assets/v4/`).
  - Removed unused `pytest-mpl` dependency from Classic `test` extra; updated bilingual docs (`docs/workflow_v4*.md`, `docs/research*.md`, `docs/upstream*.md`, `README*.md`) and skills.

## [v0.3.0] — 2026-12-31

### Unified Workflow & Architecture
- Unified the local full SciFig v3.1 workflow and the open-source `SciFig-Workflow` repository into a single canonical maintenance tree (`scifig-workflow` `0.3.0` + `scifig-workflow-classic` `3.2.0` + 23 unified skills).
- Added strict private/public separation: 9 generic document profiles are bundled in Classic resources, while personal/institutional profiles load cleanly from `%LOCALAPPDATA%/SciFig/profiles` (Windows) or `~/.config/scifig/profiles` (POSIX) or `.scifig/profiles` outside Git.
- Unified all 23 skills (`15` visualization + `8` academic-document) under `skills/scifig-*` with updated `skills/verify.py` and bilingual indexes.
- Added unified maintenance CLI `scifig-sync` (`status`, `doctor`, `verify`, `publish-check`, `publish`, `rollback`).

### Scientific Visualization Upgrades (`scifig-workflow`)
- **Expanded Generic CSV Plotting (`plot --kind`)**: expanded from `line`/`scatter` to 13 chart types (`line`, `scatter`, `grouped_bar`, `point_interval`, `box`, `violin`, `heatmap`, `error_band`, `confusion`, `sensitivity`, `ablation`, `tradeoff`, `multi_panel`) with categorical x-axis, ISO-8601 date/datetime support, `--facet`, `--stat sd|sem|iqr|minmax`, WCAG-checked matrix label contrast, LF SVG export, and full SHA-256 `verify()` provenance.
- **Smart Chart Recommender (`recommend`)**: added `scifig-workflow recommend <csv>` to profile column types, missingness, repeated IDs, and summary columns, returning ranked chart candidates, CLI suggestions, and explicit statistical ambiguities without guessing sampling designs.
- **Upgraded Figure Audit & 120-Pair Benchmark**: fixed `mark_rim` and `rim_clip` marker-radius checks; added `axes_overlap`, `bar_nonzero_baseline`, `missing_colorbar` warning upgrade, and Word 2024 PDF downsampling detection (`word_svg_rasterized` / `word_png_downsampled`). Expanded `tools/audit_benchmark.py` to 120 diverse pairs (80 dev + 40 holdout; 240 specimens) achieving 120/120 detection and 0/120 false positives.
- **Performance Optimization**: cached `source_hashes()` / `versions()` and reused a single Agg draw across live audit, PNG export, and thumbnail generation; 12-case gallery 3-run median improved from `8.357 s` (v0.2.0) / `6.596 s` (v0.1.0) to `5.612 s`.
- **Static Gallery Prototype**: added `tools/build_site.py` to generate a self-contained bilingual HTML gallery locally.

### Classic & Academic Document Engine (`scifig-workflow-classic 3.2.0`)
- Enabled `scifig.documents` CLI groups (`document`, `template`, `latex`, `equation`, `table`, `citation`, `pdf`) by default with lazy loading.
- Bundled 9 generic public profiles, `config/ai_policies.yaml`, 32 pure-SVG vector primitives, offline Typst/CeTZ helpers, and 11 LaTeX smoke sources; restored full open-science categorical palettes alongside Classic `semantic_defaults`; fixed `bibtexparser>=2.0` dependency constraint.
- Migrated full Classic & document test suites (332 passed + 1 opt-in live Word COM test collected as 333 non-render tests, plus 48 template render tests).

## [v0.2.0] — 2026-12-31
- Added CSV diagnostics (`diagnose`), 5 publication venue profiles, live & exported figure checks, manifest verification (`verify`), 21 curated gallery cases, 4 controlled before/after redraws, LF SVG normalization, and Classic `3.1.0.post2`.

## [v0.1.0] — 2026-12-31
- Initial public release with portable CSV plotting, 12 worked examples, bilingual docs, and 15 visualization skills.
