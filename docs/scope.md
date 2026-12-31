# What ships

[Home](../README.md) · [简体中文](scope.zh-CN.md)

| Component | Source and license | Public entry and evidence | Limits |
| --- | --- | --- | --- |
| Portable workflow | Original Python code, MIT | [CLI](../src/scifig_workflow/cli.py) · [tests](../tests) | Numeric x, up to six groups, explicit interval bounds, local files |
| Worked examples | Original deterministic simulations and diagrams, MIT | [Gallery](gallery.md) · [independent calculations](../tests/test_recompute.py) | Illustrations only. Four controlled redraws, zero verified historical pairs |
| Classic | Portable adaptation of the MIT SciFig 3.1 line | [Installation and checks](../classic/README.md) | Separate environment. Templates may need CJK fonts. Optional applications have separate licenses |
| Skills | 15 project-local adaptations and recipes, MIT | [Index](../skills/README.md) · [example checker](../skills/verify.py) | Client discovery varies. English instructions and bilingual summaries |
| Fonts and dependencies | [Notices](../THIRD_PARTY_NOTICES.md) | DejaVu subsets in gallery files | No proprietary font installer or vendored plotting library |

The main wheel contains Python, a CSV, themes, submission profiles and case generators. Download the repository to obtain the prebuilt gallery, skills and Classic source. The main Python import is `scifig_workflow`. Keep the Classic `scifig` namespace separate from any unrelated distribution.

The public [navigation project](https://github.com/AJ1E/Adaptive-Kalman-Filtering/tree/0f2d1cf4692f18e8219a7dc2762a179b6e784815) has a plotting script, but no direct SciFig call was identified in that script. Our [navigation case](cases/kalman.md) is a fresh simulation. No historic research results, institutional templates, nonredistributable assets, workstation settings or external service credentials are included. The portable checks do not exercise Word automation or guarantee print compliance.
