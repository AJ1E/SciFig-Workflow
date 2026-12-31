---
name: scifig-academic-document
description: "Route course papers, lab reports, theses, proposals and IEEE/ACM/ML manuscripts across Word Native COM, TeX Live LaTeX and Typst with copy-only safety and content-integrity diff. 学术文档总控路由：识别论文与报告类型，编排模板提取、副本排版、公式/三线表/引用、导出、逐页审查与内容零篡改核验。"
---

# Route and orchestrate an academic document workflow

## Workflow

1. Identify the document category (`course_paper`, `experiment_report`, `zh_paper`, `zh_thesis`, `master_thesis`, `proposal`, `midterm`, `tech_report`, `en_paper`, `ieee`, `acm`, `ml_conference`, or `custom`) and never bleed rules across courses or degree levels.
2. Select the typesetting engine by target template:
   - **Word Native COM (`scifig.documents.word_com`)**: required for `.docx`/`.dotx` templates, editable OMML equations, multi-section headers/footers, TOC refresh, and preserving Zotero/EndNote fields. Never use LibreOffice or WPS as a substitute.
   - **TeX Live LaTeX (`scifig.documents.latex_engine`)**: preferred for IEEE, ACM, ML conference `.tex` classes, heavy mathematics, TikZ/PGFPlots, and BibTeX/Biber (`biblatex-gb7714-2015`). Keep `shell_escape=False` by default.
   - **Typst**: suitable for lightweight vector technical reports and fast vector previews.
3. Follow the copy-only 20-step loop across the 7 specialist skills:
   - [scifig-template-extractor](../scifig-template-extractor/SKILL.md) to inspect `.docx` OOXML or `.pdf` geometry with provenance tags.
   - [scifig-academic-typesetting](../scifig-academic-typesetting/SKILL.md) to load and merge isolated YAML profiles (`user_explicit > official_spec > extracted_template > general_reference`).
   - [scifig-word-formatting](../scifig-word-formatting/SKILL.md) or [scifig-latex-typesetting](../scifig-latex-typesetting/SKILL.md) to format a working copy only, never overwriting the source manuscript.
   - [scifig-equation-table-citation](../scifig-equation-table-citation/SKILL.md) for editable OMML equations, three-line tables with zero data changes, and bidirectional citation verification.
   - [scifig-research-visualization](../scifig-research-visualization/SKILL.md) and [scifig-paper-export](../scifig-paper-export/SKILL.md) for vector figures at target column width (avoiding Word 200 ppi PNG downsampling and 96 ppi translucent SVG rasterization).
   - [scifig-pdf-layout-review](../scifig-pdf-layout-review/SKILL.md) to audit rendered PDF pages programmatically and inspect the page PNGs visually.
   - [scifig-document-compliance-diff](../scifig-document-compliance-diff/SKILL.md) to produce the five-state compliance ledger, bounded 2–3 round autofix, and full content-integrity diff.

## Example

Run in a fresh folder with `scifig-workflow-classic[documents,pdf]` installed to list bundled profiles (plus any local private profiles in `%LOCALAPPDATA%/SciFig/profiles` or `.scifig/profiles`) and inspect a document copy:

```sh
scifig-classic template list --json
scifig-classic latex doctor --json
```

## Checks and limits

Never write in place to an original manuscript; confirm identical source SHA-256 before and after every run. Never fabricate citations, DOIs, experimental numbers, or official rules. Unspecified rules stay `null` and require explicit user confirmation before automated formatting applies them.
