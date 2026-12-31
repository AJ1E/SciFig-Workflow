# Four comparisons using the same data

[Home](../README.md) · [Gallery](gallery.md) · [Installation](install.md) · [简体中文](comparison.zh-CN.md)

Each pair uses the same synthetic records (seed `42`), statistical definitions, units and axis ranges. The script generates a simple Matplotlib baseline alongside the styled figure in the same run. No historical figures are used. Select either image for a larger view.

After installation, run the command under each pair. In `figures/<case>/`, compare `baseline.png` with `figure.png`. The counts below describe these examples only.

<a id="intervals"></a>

## Read an estimate and both limits

| Matplotlib baseline | SciFig Workflow |
| :---: | :---: |
| [![Six risk differences shown as points with 95% confidence intervals around a zero line.](../gallery/intervals/baseline.png)](../gallery/intervals/baseline.png) | [![Six diamonds with intervals and six aligned labels giving estimates and bounds.](../gallery/intervals/figure.png)](../gallery/intervals/figure.png) |

Both plots show the same six risk differences and 95% Wald intervals. The right plot adds six labels with three numbers each. For pain relief, read +15.2 percentage points with limits of 9.3 and 21.1.

**Check at final size**  The labels take up horizontal space. Check the longest outcome and both limits at the intended print width.

[Dot and interval plot](cases/intervals.md) · [Input CSV](../gallery/intervals/data.csv) · [Drawing code · `_intervals`](../src/scifig_workflow/cases.py)

```sh
scifig-workflow gallery --case intervals --out figures
```

<a id="paired"></a>

## Find participants who slowed down

| Matplotlib baseline | SciFig Workflow |
| :---: | :---: |
| [![Twelve paired reaction times with one line color and one marker shape.](../gallery/paired/baseline.png)](../gallery/paired/baseline.png) | [![Ten descending teal lines have circles and two ascending orange lines have triangles.](../gallery/paired/figure.png)](../gallery/paired/figure.png) |

Both plots connect the same 12 pairs in milliseconds. The right plot uses two marker shapes and two colors for these data. Triangles identify the two increases and circles mark the ten decreases.

**Check at final size**  Some lines cross. If readers need to trace individual participants, label selected pairs or supply the ID table.

[Paired slope chart](cases/paired.md) · [Input CSV](../gallery/paired/data.csv) · [Drawing code · `_paired`](../src/scifig_workflow/cases.py)

```sh
scifig-workflow gallery --case paired --out figures
```

<a id="band"></a>

## Check how much individual trials diverge

| Matplotlib baseline | SciFig Workflow |
| :---: | :---: |
| [![One mean learning curve with a shaded sample standard deviation band.](../gallery/band/baseline.png)](../gallery/band/baseline.png) | [![Eight thin trial curves accompany the same mean and sample standard deviation band.](../gallery/band/figure.png)](../gallery/band/figure.png) |

Both plots summarize 408 records from eight trials at 51 epochs with a mean and ±1 sample SD. The right plot adds eight thin traces, bringing the number of curves from one to nine.

**Check at final size**  The thin lines overlap as runs converge. To compare individual runs late in training, add a separate view of the final epochs.

[Mean and SD band](cases/band.md) · [Input CSV](../gallery/band/data.csv) · [Drawing code · `_band`](../src/scifig_workflow/cases.py)

```sh
scifig-workflow gallery --case band --out figures
```

<a id="heatmaps"></a>

## Locate a month and depth across sites

| Matplotlib baseline | SciFig Workflow |
| :---: | :---: |
| [![Two grids of temperature anomalies without visible borders between cells share one color scale.](../gallery/heatmaps/baseline.png)](../gallery/heatmaps/baseline.png) | [![The same 144 temperature anomalies separated by white cell borders in two unframed panels.](../gallery/heatmaps/figure.png)](../gallery/heatmaps/figure.png) |

Both plots use a shared −3 to +3 °C scale for two sites, six depths and 12 months. The right plot gives all 144 cells white borders of 0.55 pt, removes both panel frames and changes the diverging palette.

**Check at final size**  Near-zero cells can blend with white borders. Check the CSV before reporting small differences or reading a pale cell as missing.

[Shared-scale heatmaps](cases/heatmaps.md) · [Input CSV](../gallery/heatmaps/data.csv) · [Drawing code · `_heatmaps`](../src/scifig_workflow/cases.py)

```sh
scifig-workflow gallery --case heatmaps --out figures
```
