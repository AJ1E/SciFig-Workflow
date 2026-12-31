---
name: scifig-latex-typesetting
description: "Compile and diagnose LaTeX manuscripts with TeX Live (XeLaTeX, LuaLaTeX, pdfLaTeX, latexmk, BibTeX, Biber) with shell_escape disabled by default, structured log parsing and safe auxiliary cleanup. TeX Live学术排版与编译诊断：默认禁shell-escape，支持中英文、TikZ/PGFPlots、三线表与结构化日志排错。"
---

# Build and diagnose LaTeX manuscripts with TeX Live

## Workflow

1. Run `scifig-classic latex doctor --json` (or `scifig.documents.latex_engine.latex_doctor()`) first to confirm TeX Live root discovery (from `PATH` or `SCIFIG_TEXLIVE_BASE`), tools (`pdflatex`, `xelatex`, `lualatex`, `latexmk`, `bibtex`, `biber`, `tlmgr`), and required `.sty`/`.bbx` packages.
2. Select the compiler and bibliography backend:
   - Chinese or mixed CJK/English manuscripts: `xelatex` (default) or `lualatex` with `ctex`/`xeCJK`/`fontspec`, plus `biber` + `biblatex` (`style=gb7714-2015` or `gb7714-2015ay`).
   - English IEEE, ACM, or ML conference submissions: `pdflatex` with official venue classes/styles and `bibtex` or `biber` as required.
3. Compile via `compile_latex(..., shell_escape=False, out_dir="build", timeout_s=180)` which isolates auxiliary artifacts, ignores untrusted local `latexmkrc` scripts, and enforces process-tree timeouts.
4. Inspect structured findings from `parse_latex_log`: resolve fatal `!` errors, undefined references/citations, missing fonts, and visible `Overfull \hbox` overflows without shrinking whole tables to unreadable font sizes.
5. Keep embedded figures as Type 42 vector PDFs (`width=\columnwidth` or `\textwidth`, never distorting both width and height), use `booktabs` + `threeparttable` without vertical rules, and include `\Description{...}` alt-text for ACM venues.

## Example

Verify the local TeX Live environment and inspect build options in a clean directory:

```sh
scifig-classic latex doctor --json
scifig-classic latex build --help
```

## Checks and limits

Never enable `shell_escape=True` on untrusted `.tex` sources, and remember that `shell_escape=False` alone is not a full sandbox. Clean only known auxiliary suffixes inside the dedicated `out_dir`. Always inspect rendered PDF pages visually via [scifig-pdf-layout-review](../scifig-pdf-layout-review/SKILL.md).
