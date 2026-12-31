---
name: scifig-word-formatting
description: "Format Word copies via isolated Word Native COM and OOXML with split CJK/Latin typography, multi-section page numbers, TOC refresh, lossless vector figure placement and native PDF export. Word原生排版与无损插图：私有COM锁安全会话、样式优先中英文排版、分节页码、目录刷新与纯矢量插图。"
---

# Format DOCX working copies safely with Word Native COM

## Workflow

1. Run `word_com_health()` and create a fresh working copy with `copy_docx_safely(src, dst, overwrite=False)`. Never open or overwrite the original manuscript.
2. Obey strict Word COM safety rules (`scifig.documents.word_com.WordCOMSession`):
   - Acquire the cross-process lock (`%TEMP%\scifig_word_com.lock`; never delete the lock file).
   - Launch an isolated `DispatchEx("Word.Application")` instance on the creating STA thread with `DisplayAlerts = 0`, `AutomationSecurity = 3`, `UpdateLinksAtOpen = False`, and `AddToRecentFiles = False`.
   - Never touch `Normal.dotm`, never close documents owned by the user, and never run `taskkill /IM WINWORD.EXE /F`.
3. Apply style-first typography (`scifig.documents.ooxml_utils`):
   - Set East Asian (`w:eastAsia`) and Latin (`w:ascii`, `w:hAnsi`) fonts separately on styles (`BuiltinId` headings and body styles).
   - Use exact (`w:lineRule="exact"`) or multiple (`w:lineRule="auto"`) line spacing and `w:firstLineChars="200"` indentation rather than manual spaces.
   - Configure multi-section page numbering (`upperRoman` front matter, `decimal` body restart at 1) after breaking `is_linked_to_previous` on headers/footers. Skip any profile field whose value is `null`.
4. Place vector figures via Word COM round-trip (`figure_embed.insert_figure_docx`) using opaque outlined SVG (`framealpha=1.0`, `svg.fonttype="path"`) or EMF to avoid Word 2024's ~200 ppi PNG downsampling and ~96 ppi translucent SVG rasterization. Lock aspect ratio and bind figure paragraphs to captions (`keep_with_next=True`).
5. Refresh `StoryRanges` fields and `TablesOfContents` via `update_all_fields_and_toc`, export PDF via `export_pdf_native` (`ExportAsFixedFormat` for print with heading bookmarks), and verify embedded figures with `verify_embedded_figures_in_pdf`.

## Example

Inspect a working copy, format via a profile, and export a native PDF without touching the source file:

```sh
scifig-classic document inspect --help
scifig-classic document export --help
```

## Checks and limits

Never substitute LibreOffice (`soffice`) or WPS for Word 2024 Native COM on Chinese thesis or complex OOXML documents. After exporting PDF, hand off to [scifig-pdf-layout-review](../scifig-pdf-layout-review/SKILL.md) and [scifig-document-compliance-diff](../scifig-document-compliance-diff/SKILL.md) before claiming completion.
