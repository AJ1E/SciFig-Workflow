---
name: scifig-scientific-plotting
description: "Draw grouped lines, scatter plots or supplied intervals while preserving missing values and units. 绘制分组折线、散点和给定区间，核对缺测与单位。"
---

# Plot observed values from a CSV

## Workflow

1. Inspect the UTF-8 CSV header and a few rows. Choose separate columns for numeric x and y and, if needed, a group. Keep units in labels. Check scientific ranges before rendering.
2. Connect ordered observations only where continuity has meaning. For `--kind line` require strictly increasing x within each group. Keep an explicit row with empty y at a known break. An absent row by itself leaves no break in this command.
3. Use `--kind scatter` for repeated x or independent observations. For supplied error bars use `--low` and `--high` with absolute endpoints satisfying `low <= y <= high`. Scatter and interval rows require complete numbers. Describe missing measurements and how you handled them.
4. Return the labeled figure, command, missing-data count and caption. Include the source-to-column mapping and note any reordering.

## Example

In an empty directory, draw the synthetic sensor sample at the proposed 140 mm width.

```sh
scifig-workflow sample sensors.csv
scifig-workflow plot sensors.csv --x minute --y temperature_C --group site --xlabel "Time (min)" --ylabel "Temperature (°C)" --width-mm 140 --out traces
scifig-workflow check traces/figure.svg --width-mm 140
```

North has no observation at minute 10. Inspect `traces/figure.png` for a gap between minutes 5 and 15. South should stay connected. Verify ten rows and `missing_y` of one in `traces/manifest.json`.

## Checks and limits

A log y axis requires positive observed values and lower bounds. The command draws up to six groups without aggregation. For additional groups, use consistently scaled panels and disclose selection. Confirm that a marker, line style or direct label still identifies every group in grayscale.
