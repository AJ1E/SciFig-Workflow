# Which assembly tasks run in parallel?

[Gallery](../gallery.md) · [Installation](../install.md) · [简体中文](schedule.zh-CN.md)

**Gantt chart** · Production planning · `schedule`

[![Seven tasks span 82 minutes. Frame cutting, board flashing and sensor checks overlap from minute 10 until minute 19.](../../gallery/schedule/figure.png)](../../gallery/schedule/figure.png)

[PNG](../../gallery/schedule/figure.png) · [SVG](../../gallery/schedule/figure.svg) · [Outlined SVG](../../gallery/schedule/outlined.svg) · [PDF](../../gallery/schedule/figure.pdf) · [CSV](../../gallery/schedule/data.csv) · [Manifest](../../gallery/schedule/manifest.json) · [Source](../../src/scifig_workflow/cases.py)

**Read the example.** Seven tasks span 82 minutes. Frame cutting, board flashing and sensor checks overlap from minute 10 until minute 19.

## When to use this chart

Show planned work across stations that each handle one task at a time. For critical path analysis, supply explicit dependencies and use a scheduling model.

**Watch for misinterpretation.** Parallel bars describe timing. They cannot confirm that staffing and shared equipment are sufficient.

## What the figure shows

Planned start and end times for each task in minutes. Sort tasks by start time, checking that time intervals on the same station do not overlap. Draw each bar from its start to its end and distinguish stations by fill and pattern.

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/schedule/`.

```sh
scifig-workflow gallery --case schedule --out figures
```

## Use your data

Save [data.csv](../../gallery/schedule/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

Provide 2–10 unique `task` names across up to three `station` names. Enter nonnegative `start_min` and strictly later `end_min` in elapsed minutes.

Use one clock origin. A station may start a new task exactly when the previous task ends.

```sh
scifig-workflow gallery --case schedule --input MY.csv --out figures-custom
```
