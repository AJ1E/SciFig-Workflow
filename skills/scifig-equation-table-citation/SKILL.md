---
name: scifig-equation-table-citation
description: "Build and audit editable Word OMML equations (no bitmap fallback), publication three-line tables (zero data mutation) and GB/T 7714/IEEE/ACM/APA citations while protecting Zotero/EndNote fields. 学术公式、三线表与参考文献核验：原生可编辑OMML、1.5/0.75/1.5pt三线表与双向引用域保护。"
---

# Audit and format equations, three-line tables, and citations

## Workflow

1. **Equations (`scifig.documents.equations`)**:
   - Convert LaTeX to native editable Word OMML (`<m:oMath>`) using `latex2mathml` + runtime-located local Office `MML2OMML.XSL` (never redistribute Microsoft's XSL) with pure-`lxml` fallback.
   - Format display equations in a borderless 3-column layout table (balanced left margin, centered OMML, right-aligned `SEQ` field number in Times New Roman with optional bookmark for `REF` cross-references). Never push numbers right with spaces.
   - If a macro cannot convert cleanly, keep the raw LaTeX text and return structured warnings (`UNSUPPORTED_LATEX_MACRO`); never fall back to equation screenshots or bitmaps.
   - Run `validate_docx_equations` to catch raw LaTeX leftovers, broken OMML, or numbering issues.
2. **Three-line tables (`scifig.documents.tables`)**:
   - Apply 1.5 pt top/bottom rules (`w:sz="12"`), 0.75 pt header midrule (`w:sz="6"`), zero vertical rules, `<w:tblHeader/>` on header rows, and `<w:cantSplit/>` on all rows.
   - Upgrade existing Word tables with `format_existing_tables_three_line` to a new output copy and verify exact cell-text preservation before and after formatting. Generate LaTeX tables via `build_booktabs_latex` (`booktabs` + `threeparttable`).
3. **Citations (`scifig.documents.citations`)**:
   - Parse BibTeX with `parse_bibtex` (`bibtexparser>=2.0`) and format `gbt7714` (numeric or author-year), `ieee`, `acm`, or `apa`.
   - Audit `.docx` files read-only via `audit_docx_citations` for bidirectional in-text vs reference-list matching, DOI syntax (`validate_doi_syntax`), and optional non-blocking online checks (`verify_doi_online`, where `network_error` never counts as verified or nonexistent).
   - Preserve Word `CITATION`, Zotero `ADDIN ZOTERO_ITEM`, and EndNote `ADDIN EN.CITE` field codes intact (`w:fldChar` begin/separate/end and `w:instrText`); never flatten manager fields without explicit user instruction.

## Example

Inspect CLI subcommands for equation validation, copy-only three-line table formatting, and citation auditing:

```sh
scifig-classic equation validate --help
scifig-classic table format --help
scifig-classic citation check --help
```

## Checks and limits

Any change to a table numeric string, sign, decimal place, or unit is an immediate failure. Never fabricate bibliographic metadata or DOIs. When institutional rules contain conflicting citation specifications, leave order and style unchanged until the user chooses explicitly.
