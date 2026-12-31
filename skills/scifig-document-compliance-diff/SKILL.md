---
name: scifig-document-compliance-diff
description: "Produce five-state academic compliance ledgers, run bounded copy-only format autofix (max 2-3 rounds, rejecting regressions) and verify zero content mutation via full-dimension DOCX diff. 合规账本与内容零篡改Diff：五态规则账本、副本限轮安全修复与正文/数字/公式/表格/文献/域完整性比对。"
---

# Verify compliance ledgers, bounded autofix, and content integrity

## Workflow

1. Run `scifig.documents.compliance.check_document_compliance(docx_path, profile, pdf_path=...)` to generate a rule-level ledger where every record has exactly one of five valid statuses:
   - `auto_pass`: deterministic XML/style/metric match within profile tolerances.
   - `visual_pass`: populated only after inspecting rendered page PNGs in [scifig-pdf-layout-review](../scifig-pdf-layout-review/SKILL.md).
   - `fail`: verified rule violation.
   - `cannot_auto_verify`: requires visual review or missing PDF evidence.
   - `needs_user_confirm`: profile field is `null`, `general_reference`, or an unresolved official conflict.
2. When safe formatting violations exist, run `autofix_docx_compliance(src_docx, profile, out_docx, max_rounds=2)` (hard cap 3 rounds):
   - Write exclusively to a brand-new `out_docx` path; verify original file SHA-256 is unchanged.
   - Modify only pure formatting properties for non-`null` confirmed profile fields (styles, `w:rFonts`, sizes, spacing, margins, three-line table borders). Never touch `null` or `needs_user_confirm` rules.
3. Immediately run `scifig.documents.doc_diff.diff_documents(orig_docx, mod_docx)` after every round:
   - `expected`: TOC refresh, volatile field display updates (`PAGE`, `NUMPAGES`, `PAGEREF`, `SEQ`), pure style/formatting signature changes, and pagination shifts.
   - `unexpected` (strict veto): any body prose edit, any changed number/unit/sign/decimal, table cell text change, OMML equation change, reference/citation mutation, unexpected image SHA-256 change, or altered Zotero/EndNote/non-volatile field instruction.
4. Reject and roll back any round where `content_preserved` is `False` or where total compliance/visual failures fail to improve (no negative optimization).

## Example

Inspect CLI commands for compliance validation, bounded copy-only formatting, and original-vs-copy content diff:

```sh
scifig-classic document validate --help
scifig-classic document diff --help
```

## Checks and limits

Content mutation is an automatic veto regardless of visual score. Never weaken a profile rule to force `auto_pass`, never run unbounded autofix loops, and never convert `cannot_auto_verify` to `visual_pass` without viewing the rendered pages.
