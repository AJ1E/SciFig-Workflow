---
name: scifig-visualization-maintenance
description: "Reproduce an export, isolate regressions and document a plotting or dependency change safely. 复现图件并定位绘图代码、样式或依赖变更引发的回归。"
---

# Test a change to a plotting workflow

## Workflow

1. Select a minimal representative case and write down the expected behavior. Record the CLI version, input digest, seed, command, installed fonts, package versions and placement size. Preserve the accepted output unchanged.
2. Reproduce the baseline in an isolated environment and a new folder. Change one factor at a time in a separate environment or configuration. Keep comparison inputs and rendering parameters fixed unless they are the subject of the test.
3. Compare `manifest.json` entries for input digest, row count, statistic, processing, script digest, versions, size, DPI and issues. Compare the rendered results at equal physical width. Investigate changed values before appearance differences.
4. Save a minimal regression case with expected numerical and visual observations. Report the cause, proposed repair, recheck and any remaining platform differences. Keep the original environment available until the new one is verified.

## Example

In a fresh folder regenerate a synthetic plot from its exported table. This tests the handoff from generated to supplied data in the same installed version.

```sh
scifig-workflow --version
scifig-workflow gallery --case outage --seed 42 --out first
scifig-workflow gallery --case outage --input first/outage/data.csv --out replay
scifig-workflow check replay/outage/figure.pdf --width-mm 160
```

Compare `first/outage/manifest.json` with `replay/outage/manifest.json`. Expect the same `input_sha256` and row count. The second run uses a supplied table, so the input description and seed metadata change. Check that hours 30–38 remain missing and neither rendering connects hours 29 and 39.

## Checks and limits

Different fonts, backends or package builds can change file bytes without changing the values. A manifest identifies a run and does not preserve the full environment. Keep the input, source and dependency records. Diagnose locally. This workflow does not require remote updates, replacement of shared environments or deletion of prior results.
