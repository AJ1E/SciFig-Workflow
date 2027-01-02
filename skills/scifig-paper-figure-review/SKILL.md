---
name: scifig-paper-figure-review
description: "Check the claim, caption, legibility and accessibility of a figure as readers will see it. 结合论文主张和图注复核图件的可读性、准确性与无障碍表达。"
---

# Review a manuscript figure in context

## Workflow

1. Obtain the actual placed figure, caption, key claim, audience and final width. Read the figure alone first. Write down the comparison it appears to support and identify the marks that convey it.
2. Compare that reading to the caption and data. Check axis direction, units, baseline, sample counts, sign conventions, uncertainty labels and exclusions. Look for a plausible alternative reading.
3. Inspect the rendered figure at final size. Run `scifig-workflow placement <figure.pdf> --profile <venue_profile>` and `scifig-workflow science-audit --data <data.csv>` (or inspect `figure.assessment.json` produced by `scifig-workflow run`) to review information density, S01–S12 scientific checks, the 100-point rubric, and hard-fail scientific veto gates (`V01`–`V07`). Trace each legend symbol to a mark, verify panel order and look for clipping or data hidden under labels. Repeat in grayscale and CVD previews and inspect any color-dependent distinctions. Draft alt text stating the chart type, comparison, units and main pattern.
4. Record each issue by panel and location, evidence, reader impact, smallest useful fix and recheck result. Separate factual errors from preferences. If you lack image access, state which visual checks remain open.

## Example

Generate a synthetic pair of temperature maps in a fresh directory.

```sh
scifig-workflow gallery --case heatmaps --seed 42 --out review
scifig-workflow check review/heatmaps/figure.pdf --width-mm 165
```

Open `review/heatmaps/figure.png`. Locate the largest warm anomaly using `review/heatmaps/data.csv` and verify it falls at the Inlet surface in July. Check that depth increases downwards and the common key runs from −3 to +3 °C. If grayscale loses the distinction between warm and cool, propose signed cell annotations or a compact accompanying table.

## Checks and limits

For the report, quote a checkable observation such as “Both sites use the same limits.” State what the data cannot resolve. The maps show departures from a reference. They cannot identify the hottest absolute temperature without that reference. Keep automated findings separate from actual visual observations.
