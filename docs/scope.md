# What ships

[Home](../README.md) · [简体中文](scope.zh-CN.md)

| Component | Source and license | Public entry and evidence | Limits |
| --- | --- | --- | --- |
| Portable workflow | Original Python code, MIT | [CLI](../src/scifig_workflow/cli.py) · [tests](../tests) | 18 empirical chart kinds (`line` to `time_series`), 6 deterministic schematics, three-line tables, `plan`/`select`/`science-audit`/`placement`/`candidates`/`blind-review`/`run`, `scifig-sync`, local files |
| Worked examples | Original deterministic simulations and diagrams, MIT | [Gallery](gallery.md) · [independent calculations](../tests/test_recompute.py) | Illustrations only. Four direct controlled redraws; see [validation](validation.md) for external MIT comparison boundaries |
| Classic | Unified MIT SciFig Classic 4.0.0 + academic document engine | [Installation and checks](../classic/README.md) | 48 templates, 11 themes, 9 generic public profiles, 32 SVG primitives, CeTZ & LaTeX smoke sources, live Word/LaTeX `placement-verify`; private profiles stay outside Git |
| Skills | 23 unified skills (15 visualization + 8 academic document), MIT | [Index](../skills/README.md) · [example checker](../skills/verify.py) | Client discovery varies. English instructions and bilingual summaries |
| Fonts and dependencies | [Notices](../THIRD_PARTY_NOTICES.md) | DejaVu subsets in gallery files | No proprietary font installer or vendored plotting library |

The main wheel contains Python, a CSV, themes, submission profiles and case generators. Download the repository to obtain the prebuilt gallery, skills and Classic source. The main Python import is `scifig_workflow`. Keep the Classic `scifig` namespace separate from any unrelated distribution.

The public [navigation project](https://github.com/AJ1E/Adaptive-Kalman-Filtering/tree/0f2d1cf4692f18e8219a7dc2762a179b6e784815) has a plotting script, but no direct SciFig call was identified in that script. Our [navigation case](cases/kalman.md) is a fresh simulation. No historic research results, institutional templates, nonredistributable assets, workstation settings or external service credentials are included. The portable checks do not exercise Word automation or guarantee print compliance.
