---
name: scifig-research-visualization
description: "Plan a scientific figure from a claim, a data table and the intended reading task. 根据研究问题、数据结构和阅读任务选择图形。"
---

# Choose a figure for a research question

## Workflow

1. Ask what comparison a reader should be able to make and what one row represents. Record the independent unit, grouping, units, missingness and final width. If only a summary survives, identify which comparisons can still be supported.
2. Choose a chart by the operation the reader must perform.

   | Reader task | Candidate | Check first |
   | --- | --- | --- |
   | Follow individual change | `paired` | Correct matching and complete pairs |
   | Locate the fraction below a threshold | `ecdf` | Denominator and treatment of ties |
   | Compare cost against quality | `tradeoff` | Which direction is better on each axis |
   | Compare signed deviations across grids | `heatmaps` | Same reference, units and color limits |
   | Inspect missing observations | `plot` with explicit gaps | Expected acquisition times |

3. Run OpenSciFig 4.0 planning and selection before plotting: `scifig-workflow plan init --question "<research question>" --out figure.plan.json`, validate/route with `scifig-workflow plan route figure.plan.json`, and rank from the 26-type catalog via `scifig-workflow select <data.csv> --purpose <task>`. For end-to-end execution (planning, rendering, density check, scientific audit, CVD simulation, and placement scaling), invoke `scifig-workflow run <data.csv> --x <x> --y <y> --mode standard|strict|submission --width-mm <width> --theme <style> --out <dir>`. Use `scifig-workflow list` to inspect all 26 catalog types, 21 gallery cases, and academic themes. Retain a read-only copy of the input and record transformations separately.
4. Write a provisional caption stating the unit and comparison. Verify it against the plotted points and the source. Deliver the command, figure, caption, manifest and any unresolved question.

## Example

Run in a fresh folder with the base package installed. For a device that can spend at most 6 mJ per prediction, which tested design has the highest accuracy?

```sh
scifig-workflow gallery --case tradeoff --seed 42 --out demo
scifig-workflow check demo/tradeoff/figure.pdf --width-mm 160
```

In `demo/tradeoff/data.csv` filter `energy_mJ <= 6`, then compare `accuracy_pct`. Design D wins among the eligible synthetic points. Verify its label sits at 5.8 mJ.

## Checks and limits

A candidate is dominated when another spends no more energy, achieves at least its accuracy and improves one strictly. Preserve exact ties. The connecting line cannot establish the performance of an untested design. Report the test conditions and uncertainty before extending a comparison to deployment.
