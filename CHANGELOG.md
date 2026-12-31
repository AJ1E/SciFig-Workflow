# Changelog

All notable changes to `AJ1E/SciFig-Workflow` are documented here.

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
