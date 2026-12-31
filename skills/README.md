# SciFig Workflow skills

[简体中文](README.zh-CN.md)

Choose a recipe below. Each folder contains one standalone `SKILL.md` with an English workflow, an English and Chinese description, and a synthetic example. You can follow the instructions manually or ask an assistant to explain and report in your preferred language. Keep CLI options, column names and filenames unchanged.

## Try one locally

1. Start in the repository root. Activate the project environment with `scifig-workflow` installed. Check `scifig-workflow --version`. The package provides the CLI. Skill files are separate and require no registration to read.
2. If your assistant supports `.agents/skills/` in a project, copy the selected directory there. The example below uses the plotting skill. Replace its name with any entry from the index to select another. `copytree` stops if the destination already exists. Check existing copies manually before updating.

```sh
python -c "from pathlib import Path; from shutil import copytree; name='scifig-scientific-plotting'; copytree(Path('skills')/name, Path('.agents/skills')/name)"
```

3. Reopen the project or refresh your client's skill list if needed. Clients differ in their search paths, trust settings and support for explicit selection. Where dollar-name invocation is supported, try this prompt.

> $scifig-scientific-plotting Use the synthetic sensor example in a fresh folder. Explain the missing reading, show the command and report the final figure width.

If the skill is missing from the picker, open `skills/scifig-scientific-plotting/SKILL.md` and instruct the assistant to follow that file. Always use a new working folder for a demo. Reusing an output directory can replace previous figures. Examples use local files and require no network after the dependencies are installed. A hosted assistant may process files remotely, so check its data settings before providing unpublished material.

To remove a copy, check for local edits, preserve any you need and remove only the project folder you copied, such as `.agents/skills/scifig-scientific-plotting/`. Leave the source and other skills in place. Refresh discovery. These instructions make no changes to a global skills directory.

## Skill index

The full folder name is also the invocation name. The `scifig-` prefix distinguishes these recipes from similarly named skills.

| Skill | Use it to |
| --- | --- |
| [scifig-research-visualization](scifig-research-visualization/SKILL.md) | Plan a scientific figure from a claim, a data table and the intended reading task. |
| [scifig-scientific-plotting](scifig-scientific-plotting/SKILL.md) | Draw grouped lines, scatter plots or supplied intervals while preserving missing values and units. |
| [scifig-scientific-design-system](scifig-scientific-design-system/SKILL.md) | Define reusable styles and check typography, contrast and non-color cues at final size. |
| [scifig-figure-composer](scifig-figure-composer/SKILL.md) | Plan and inspect multi-panel figures, common scales, legends, insets and panel references. |
| [scifig-scientific-schematics](scifig-scientific-schematics/SKILL.md) | Build a process diagram from named stages, directed edges and reconciled branch counts. |
| [scifig-scientific-statistics](scifig-scientific-statistics/SKILL.md) | Check independent units, pairing, interval methods and the meaning of error bars or bands. |
| [scifig-federated-learning-visualization](scifig-federated-learning-visualization/SKILL.md) | Compare federated methods by round, independent runs, client outcomes or communication budget. |
| [scifig-kalman-visualization](scifig-kalman-visualization/SKILL.md) | Plot Kalman filter error traces and distinguish receiver noise, state covariance and consistency diagnostics. |
| [scifig-robotics-control-viz](scifig-robotics-control-viz/SKILL.md) | Visualize robot motion, synchronized telemetry and control responses with explicit frames, timing and tolerances. |
| [scifig-figure-data-audit](scifig-figure-data-audit/SKILL.md) | Audit the source, transformations and plotted values of a scientific figure, including missing observations. |
| [scifig-paper-export](scifig-paper-export/SKILL.md) | Prepare editable, outlined and raster figure files and verify them in the destination document. |
| [scifig-pdf-preflight](scifig-pdf-preflight/SKILL.md) | Check PDF, SVG, PNG or TIFF dimensions, font evidence and effective image resolution before submission. |
| [scifig-paper-figure-review](scifig-paper-figure-review/SKILL.md) | Check the claim, caption, legibility and accessibility of a figure as readers will see it. |
| [scifig-figure-blind-review](scifig-figure-blind-review/SKILL.md) | Conduct a masked A/B figure comparison, swap presentation order and disclose AI involvement and limitations. |
| [scifig-visualization-maintenance](scifig-visualization-maintenance/SKILL.md) | Reproduce an export, isolate regressions and document a plotting or dependency change safely. |

### Academic document skills (optional Classic + document engine)

| Skill | Use it to |
| --- | --- |
| [scifig-academic-document](scifig-academic-document/SKILL.md) | Route course papers, lab reports, theses and venue manuscripts across Word Native COM, TeX Live LaTeX and Typst. |
| [scifig-academic-typesetting](scifig-academic-typesetting/SKILL.md) | Manage 13 isolated academic profile categories, four-tier precedence merging and null-safe provenance rules. |
| [scifig-template-extractor](scifig-template-extractor/SKILL.md) | Extract Word OOXML styles, themes, numbering and sections, or estimate PDF layout geometry with uncertainty tags. |
| [scifig-word-formatting](scifig-word-formatting/SKILL.md) | Format DOCX working copies safely via isolated Word Native COM, multi-section page numbers and lossless vector figures. |
| [scifig-latex-typesetting](scifig-latex-typesetting/SKILL.md) | Compile and diagnose LaTeX documents with TeX Live (`shell_escape=False`), structured log parsing and safe aux cleanup. |
| [scifig-equation-table-citation](scifig-equation-table-citation/SKILL.md) | Build and verify editable Word OMML equations, zero-mutation three-line tables and GB/T 7714/IEEE/ACM/APA citations. |
| [scifig-pdf-layout-review](scifig-pdf-layout-review/SKILL.md) | Render PDFs page by page, run layout/font/PPI audits and enforce visual inspection before sign-off. |
| [scifig-document-compliance-diff](scifig-document-compliance-diff/SKILL.md) | Generate five-state compliance ledgers, run bounded copy-only autofix and verify zero content mutation via full diff. |

## Check the collection

From the repository root, run [verify.py](verify.py) with Python. The first command checks all 23 skill index links, names, descriptions and example structures with the standard library. The second also runs the base `scifig-workflow` examples in temporary directories. Visual judgments and human review remain separate.

```sh
python skills/verify.py
python skills/verify.py --examples
```

The 15 visualization skills use `scifig-workflow`. The 8 academic document skills use the optional Classic extension (`scifig` / `scifig-classic`), which can be installed in the same unified local environment or in a separate virtual environment.
