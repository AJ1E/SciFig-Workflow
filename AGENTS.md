# AGENTS.md — Unified SciFig Workflow Maintenance & Execution Rules

This repository (`AJ1E/SciFig-Workflow`) is the **single canonical source of truth** for the unified SciFig scientific visualization and academic document workflow (`scifig-workflow` + `scifig-workflow-classic` + 23 unified skills).

## Long-Term Maintenance Rules

1. **Single Canonical Source**: This repository is the sole authoritative source for all shared SciFig core code, templates, themes, skills, tests, and documentation.
2. **No Duplicate Maintenance Trees**: Never create a second long-lived copy of the shared SciFig source tree (no parallel `_Old`, `_New`, `_Merged`, `_v3`, or `_Backup` source folders inside the workspace).
3. **Live Local Editable Development**: Local production environments install both packages in editable mode from this repository (`pip install -e .` and `pip install -e "./classic[documents,pdf,palettes,diagrams,test]"`), so source edits take effect directly on restart without copying files between folders.
4. **Public Release Gate**: General-purpose improvements are published to GitHub from this same repository only after automated tests, clean wheel/sdist checks, and public-scope privacy audits pass (`scifig-sync publish-check`).
5. **Strict Private/Public Separation**: Private institutional profiles, course reports, unpublished papers, raw experimental datasets, credentials, and personal maintenance reports must stay outside Git (for example in `%LOCALAPPDATA%\SciFig\` on Windows, `~/.config/scifig/` on POSIX, or a gitignored `.local/` override) and must never enter Git history, tags, releases, wheels, or sdists.
6. **Cross-Project Standard Entry Points**: Other research projects invoke SciFig through standard entry points (`scifig-workflow`, `scifig-classic`, `scifig`, `scifig-sync`) without duplicating SciFig source code inside project directories.
7. **Backward Compatibility**: Maintain compatibility for existing `scifig_workflow` and `scifig` APIs, CLI commands, and manifest schemas unless a versioned breaking change is explicitly documented.
8. **Regression Discipline**: Run unit tests, gallery/manifest verification, skill validation (`python skills/verify.py`), and Classic/document regression checks after substantive changes.
9. **Active Path Verification**: After environment or skill updates, verify active entry points (`scifig-sync status` / `scifig-sync doctor`) including `sys.executable`, `scifig_workflow.__file__`, `scifig.__file__`, and skill targets.
10. **Pre-Publish Diff Verification**: Before publishing, verify local Git SHA, branch cleanliness, remote `origin/main` alignment, and package build integrity.
11. **Explicit Release Publishing**: Sync to GitHub only during explicitly authorized release/publish workflows.
12. **No Automatic Public Uploads**: Routine local file saves never automatically push or publish to GitHub.

## Scientific & Academic Integrity Guardrails

- **Zero Data Fabrication**: Treat input CSV/NPZ/JSON files as read-only; never invent raw points, synthetic error bands, or unverified statistics.
- **Deterministic Vector Outputs**: Use deterministic plotting/vector code (Matplotlib, D2, Typst/CeTZ, SVG/Inkscape) for empirical plots and technical schematics; write SVGs with LF line endings and record SHA-256 provenance.
- **Copy-Only Document Engine**: Academic document pipelines (`scifig.documents.*`) never overwrite original manuscripts, never convert equations to bitmaps, never mutate table data, and always verify zero content mutation via `diff_documents`.
- **Isolated Word COM**: On Windows, Word automation runs strictly through `WordCOMSession` (`DispatchEx` + `%TEMP%\scifig_word_com.lock`, `AutomationSecurity=3`, never touching `Normal.dotm`, never killing user `WINWORD.EXE`).
- **Safe LaTeX Default**: `compile_latex` keeps `shell_escape=False` by default and cleans only known auxiliary files inside its dedicated output directory.
- **Visual Sign-Off**: Automated audits supplement but never replace visually inspecting rendered PNG/PDF outputs before publication.
