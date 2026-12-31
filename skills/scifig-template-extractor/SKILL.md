---
name: scifig-template-extractor
description: "Extract formatting profiles from Word OOXML styles, themes, numbering, multi-section headers/footers and placeholders, or estimate layout geometry from PDFs with explicit uncertainty tags. 学术模板深度提取：解析Word OOXML样式继承与分节，或对PDF做带置信度标注的几何反推。"
---

# Extract formatting rules from DOCX and PDF templates

## Workflow

1. Open the template or sample read-only; never edit the original file. For legacy `.doc` files, convert a working copy via Word Native COM before inspecting OOXML.
2. For `.docx` files (`scifig.documents.template_extractor.extract_docx_profile`), inspect all OOXML layers directly:
   - `word/styles.xml`: `w:docDefaults`, `w:basedOn` inheritance chains (with cycle guard), `styleId` vs `w:name`, and separate style definitions from direct paragraph/run overrides.
   - `word/theme/theme1.xml`: resolve `asciiTheme` and `eastAsiaTheme` to actual Latin and East Asian font families.
   - `word/numbering.xml`: resolve `w:numId -> w:abstractNumId -> w:lvl` formats (`decimal`, `chineseCounting`, `lvlText`).
   - All `sectPr` elements: page size, margins, header/footer references (`default`/`even`/`first`), `w:titlePg`, `evenAndOddHeaders`, and `w:pgNumType` (Roman vs Arabic restarts).
   - Zone classification and placeholders (`DocxModel.classify_zones()` and `find_placeholders()`) so cover titles or placeholder text never pollute body typography statistics.
3. For `.pdf` files (`extract_pdf_profile`), label every inferred field with `source: "pdf_heuristic"`, confidence, and uncertainty notes. Clearly distinguish what geometry can estimate (approximate margins, modal font size, baseline spacing, columns) from what PDF cannot prove (exact Word style names, exact vs multiple line-spacing intent, `sectPr` ownership, or OMML source).
4. Separate what a format specification document *uses on itself* from what its text *prescribes* for the manuscript.

## Example

Extract a validated YAML profile from a `.docx` or `.pdf` template into a new file without overwriting existing outputs:

```sh
scifig-classic template list --json
scifig-classic template extract --help
```

## Checks and limits

Never present a PDF heuristic estimate as exact OOXML or an official specification. Output YAML must validate against `PROFILE_JSON_SCHEMA` (`additionalProperties: false`), placing raw evidence and low-coverage warnings inside `extraction_metadata`.
