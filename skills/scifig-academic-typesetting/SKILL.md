---
name: scifig-academic-typesetting
description: "Manage isolated academic formatting profiles, four-tier precedence merging, explicit conflict logs and null-safe provenance rules. 学术排版配置与溯源治理：管理13类隔离格式Profile、四级优先级合并与显式冲突日志，严守null安全纪律。"
---

# Govern academic formatting profiles and rule precedence

## Workflow

1. Choose one of the 13 isolated categories in `scifig.documents.profile_schema.PROFILE_CATEGORIES` (`course_paper`, `experiment_report`, `zh_paper`, `zh_thesis`, `master_thesis`, `proposal`, `midterm`, `tech_report`, `en_paper`, `ieee`, `acm`, `ml_conference`, `custom`). Keep institution-specific or private profiles outside Git in `.scifig/profiles/` or the per-user private directory (`%LOCALAPPDATA%/SciFig/profiles` on Windows, `~/.config/scifig/profiles` on POSIX, or `$SCIFIG_LOCAL_DIR/profiles`).
2. Respect the strict four-tier precedence ladder: `user_explicit (40) > official_spec (30) > extracted_template (20) > general_reference (10)`.
3. Enforce null-safe schema discipline:
   - Write only verified rules into main schema fields (`official_status: verified_official` requires an official URL, year, and applicable degree/venue scope).
   - Leave unconfirmed or `general_reference` candidate values as `null` in main fields and record candidates under `extraction_metadata.raw_evidence` plus human-readable notes in `extraction_metadata.uncertainties`.
   - Distinguish fixed line spacing (`line_spacing_pt` + `line_spacing_rule: "exact"`) from multiple spacing (`line_spacing_multiple`); never write a point value such as `20` into a multiplier field.
4. Merge profiles only through `merge_profiles(..., on_conflict="precedence", return_report=True)` so every conflict is logged in `extraction_metadata.merge_conflicts` instead of silently overwritten.

## Example

List available profiles across project, local private, and bundled public tiers, and validate a merged profile in a fresh workspace:

```sh
scifig-classic template list --json
scifig-classic document inspect --help
```

## Checks and limits

Never copy rules from a course report into a thesis profile or apply doctoral rules as official professional-master rules. When an official specification contains internal contradictions (for example conflicting citation styles or abstract length rules), mark them `needs_user_confirm` and pause automated reformatting of that rule until the author confirms.
