# From CSV to a figure at publication width

[Home](../README.md) · [Install](install.md) · [FAQ](faq.md) · [简体中文](tutorial.zh-CN.md)

Start in an empty working directory with your environment active. Each command fits on one line in PowerShell and Unix shells. Use a fresh output directory for each variant because reruns replace matching filenames.

## 1. Plot two sites and verify a gap

```sh
scifig-workflow sample weather.csv
scifig-workflow diagnose weather.csv --x minute --y temperature_C --group site
scifig-workflow plot weather.csv --x minute --y temperature_C --group site --xlabel "Time (min)" --ylabel "Temperature (°C)" --width-mm 90 --out weather
scifig-workflow verify weather --input weather.csv
```

Open `weather/figure.png`. The blue North line stops at minute 5 and resumes at 15. The row `10,,North` keeps the observation time and leaves the temperature empty. Deleting that row would connect the two points across the gap. South has a value at minute 10 and stays continuous.

For a line without error bars, keep the x and group fields even when y is missing. Each group needs at least one observed y. Scatter plots and plots with bounds require complete numeric rows.

## 2. Replace the columns and add error bars

Save this illustrative table as `readings.csv` in UTF-8. Each row holds a probe's mean voltage and the endpoints of mean ±1 sample standard deviation (SD) at one time.

```csv
elapsed_s,probe,mean_mV,low_mV,high_mV
0,A,4.0,3.7,4.3
5,A,5.2,4.8,5.6
10,A,5.7,5.2,6.2
0,B,3.8,3.6,4.0
5,B,4.1,3.8,4.4
10,B,4.5,4.1,4.9
```

```sh
scifig-workflow plot readings.csv --x elapsed_s --y mean_mV --group probe --low low_mV --high high_mV --xlabel "Time (s)" --ylabel "Voltage (mV)" --width-mm 90 --dpi 300 --out voltage
scifig-workflow check voltage/figure.pdf --width-mm 90
```

| Role | Weather column | Voltage column |
| --- | --- | --- |
| `--x` | `minute` | `elapsed_s` |
| `--y` | `temperature_C` | `mean_mV` |
| `--group` | `site` | `probe` |
| `--low`, `--high` | omitted | `low_mV`, `high_mV` |

For your own CSV, change the filename and map each option to a distinct, exact header. Omit `--group` for one series. Use at most six nonempty group labels. Line plots follow input order and require strictly increasing x within each group. For repeated observations at the same x, try `--kind scatter`. Keep numeric cells free of units and update both axis labels. Changing a label leaves the numbers unchanged.

**Supply absolute endpoints.** At 5 s, probe A has mean 5.2 mV and SD 0.4 mV. Supply 4.8 and 5.6. For a 95% confidence interval (CI), supply the lower and upper limits from your analysis, which can be asymmetric. Both bounds must satisfy `low <= y <= high`. The generic `plot` command draws the supplied values without calculating statistics. State the interval type, sample size and method in the caption.

## 3. Use the same table in Python

```python
from scifig_workflow import inspect_file, plot

result = plot(
    "readings.csv", x="elapsed_s", y="mean_mV", group="probe",
    low="low_mV", high="high_mV", xlabel="Time (s)", ylabel="Voltage (mV)",
    width_mm=90, dpi=300, out="voltage_api",
)
print(result["rows"], result["issues"])
report = inspect_file("voltage_api/figure.pdf", width_mm=90)
print(report["min_text_pt"], report["issues"])
```

Expect six rows. The first list covers the live Matplotlib figure. The second covers the exported PDF, including a reminder to review it visually. See [how to interpret checks](checks.md).

## 4. Choose the final file

The example uses 90 mm as a sample column width. Set `--width-mm` to the actual space available (65–300 mm, default 160). Set `--dpi` to an integer from 72 to 600 (default 300). On `check`, the width simulates placement and leaves the file unchanged. Verify the [journal's current requirements](journals.md) and inspect the figure at that size.

| Output in `voltage/` | Use |
| --- | --- |
| `figure.pdf` | Place in the manuscript and check font embedding. |
| `figure.svg` | Edit live text on a machine with matching fonts. |
| `outlined.svg` | Preserve glyph shapes as paths when fonts differ. |
| `figure.png`, `thumb.png` | Use the full PNG for raster delivery and the thumbnail for browsing. |
| `manifest.json` | Record options, dimensions, versions, checksums and live audit findings. |

Remove leading and trailing spaces from group names and case identifiers. Keep the original CSV privately alongside your analysis. The manifest command is a portable recipe. Substitute your private path for MY.csv and choose a fresh output folder. Paths are deliberately omitted. User tables are not copied into the output. Review the manifest and figures for identifying labels before sharing.

## 5. Try a worked analysis

```sh
scifig-workflow gallery --case band --seed 42 --out examples
```

Open `examples/band/data.csv` to see individual trials and `examples/band/figure.pdf` to see their mean ±1 sample SD by epoch. To substitute trials, save an edited copy as `trials.csv` and run `scifig-workflow gallery --case band --input trials.csv --out my_results`. Follow the [band case's input rules](cases/band.md). Explore the [gallery](gallery.md) or [compare styles on identical data](comparison.md).

## 6. Diagnose a table and verify the exports

`diagnose` counts empty cells, finite numbers, distinct nonempty values and exact duplicate rows. It never deletes or sorts observations. Supply both `--x` and `--y` to check numeric order within each group. Add `--unit participant` when `participant` is the **ID of a sampling unit**. Give physical units separately in axis labels. Header hints about time, row numbers and summaries are heuristics. Confirm the design before connecting observations or calculating uncertainty. With only a group mean, show the estimate. Do not reconstruct individual points or invent bounds.

```sh
scifig-workflow diagnose examples/band/data.csv --x epoch --y accuracy_pct --unit trial
scifig-workflow verify examples/band
scifig-workflow verify voltage --input readings.csv
```

Repeated trial IDs mean 408 rows describe eight trajectories. Use the [band analysis](cases/band.md) for their pointwise mean and sample SD. The `--unit` option does not regroup or average rows. On the earlier sensor example, change one temperature in a **copy** of `weather.csv` and pass the copy to `verify weather --input`. The old outputs now have a different input hash. Rebuild under a new name.

Version 2 manifests record input bytes by SHA-256, the main script, rendering and audit sources, environment versions and export hashes. `verify` checks an existing **trusted** manifest. It reports missing or changed files and version drift, returns 1 for mismatches and never runs the recorded command. It cannot authenticate the manifest, check edits to descriptive fields, recover data from a hash or guarantee identical fonts and operating systems. Rebuild pre-0.2 bundles in a fresh directory. In Python, import `diagnose` and `verify` from `scifig_workflow`.

## 7. Use one table in two fields

Save the [synthetic monitoring table](../examples/microclimate.csv) as `microclimate.csv`. Two identical instruments with active cooling record air temperature and instantaneous power at two sites. Inspect temperature over time, then power against temperature.

```sh
scifig-workflow plot microclimate.csv --x hour --y air_C --group site --xlabel "Local time (h)" --ylabel "Air temperature (°C)" --width-mm 88.9 --out climate
scifig-workflow diagnose microclimate.csv --x air_C --y power_W --group site
scifig-workflow plot microclimate.csv --kind scatter --x air_C --y power_W --group site --xlabel "Air temperature (°C)" --ylabel "Input power (W)" --width-mm 88.9 --out power
scifig-workflow verify power --input microclimate.csv
```

At 14:00 the roof is 31 °C and the garden is 27 °C. Air temperature falls in the last record for each site. A line using temperature as x fails at record 5. Scatter preserves the observed pairs. At 25 °C the roof instrument uses 22 W and the garden instrument 21 W at different times. Ten readings do not imply ten independent trials, a causal effect or a measurement of energy in Wh.

## 8. Recommend charts, expand plot kinds, and check your environment

When exploring an unfamiliar CSV, run `recommend` first to inspect column types (numeric, categorical, ISO-8601 datetime), missingness, repeated unit IDs and explicit statistical ambiguities before choosing `--kind`:

```sh
scifig-workflow recommend microclimate.csv --x hour --y air_C --group site
scifig-workflow plot microclimate.csv --kind error_band --stat sd --x hour --y air_C --group site --out band_out
scifig-workflow plot microclimate.csv --kind grouped_bar --x hour --y air_C --group site --out bar_out
scifig-workflow plot microclimate.csv --kind tradeoff --x power_W --y air_C --higher-is-better y --out pareto_out
scifig-workflow plot microclimate.csv --kind sensitivity --x power_W --y air_C --log-x --out sens_out
```

Supported `--kind` values are `line`, `scatter`, `grouped_bar`, `point_interval`, `box`, `violin`, `heatmap`, `error_band`, `confusion`, `sensitivity`, `ablation`, `tradeoff`, and `multi_panel`. Pass `--facet <col>` to split panels with shared outer labels, `--stat sd|sem|iqr|minmax` for explicit repeated-row summaries (recorded in `manifest.json`), or `--baseline <value>` on `ablation` to plot deltas against a named baseline. Inside a repository checkout, run `scifig-sync status` and `scifig-sync doctor` to verify active packages, global skills and optional toolchains.
