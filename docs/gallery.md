# SciFig Workflow · Figure gallery

[Home](../README.md) · [Tutorial](tutorial.md) · [Compare styles](comparison.md) · [简体中文](gallery.zh-CN.md)

Choose a question or preview to open a worked example with code, data and downloadable figures. All 12 examples use synthetic data generated with seed 42.

[Compare groups](#groups) · [Follow change over time](#time) · [Assess performance](#performance) · [Explain an experiment](#design)

<a id="groups"></a>

## Compare groups

| [Dot and interval plot](cases/intervals.md) | [Paired slope chart](cases/paired.md) | [Box plot with points](cases/box.md) |
| :--- | :--- | :--- |
| [![Six differences with 95% intervals. Pain relief shows the largest difference at +15.2 percentage points.](../gallery/intervals/thumb.png)](cases/intervals.md) | [![Paired reaction times in milliseconds. Ten lines fall after the intervention and two rise.](../gallery/paired/thumb.png)](cases/paired.md) | [![Thickness for 20 specimens per process. Spray has the highest median, followed by Dip and Spin.](../gallery/box/thumb.png)](cases/box.md) |
| [How much do event rates differ by outcome?](cases/intervals.md)<br>Clinical research · `intervals` | [How many participants reacted faster afterward?](cases/paired.md)<br>Behavioral science · `paired` | [How does film thickness vary by process?](cases/box.md)<br>Materials science · `box` |

<a id="time"></a>

## Follow change over time

| [Mean and SD band](cases/band.md) | [Gapped time series](cases/outage.md) | [Position error traces](cases/kalman.md) |
| :--- | :--- | :--- |
| [![Accuracy rises and levels off across eight trials. A band shows the mean ±1 sample standard deviation.](../gallery/band/thumb.png)](cases/band.md) | [![Hourly river temperatures over 72 hours with no line across missing hours 30 through 38.](../gallery/outage/thumb.png)](cases/outage.md) | [![GNSS noise rises from 40 to 79 seconds in the upper panel. Below, the adaptive filter generally has smaller errors during this period.](../gallery/kalman/thumb.png)](cases/kalman.md) |
| [How much do training runs vary at each epoch?](cases/band.md)<br>Machine learning · `band` | [When did river monitoring lose observations?](cases/outage.md)<br>Hydrology · `outage` | [How do two filters respond when GNSS quality drops?](cases/kalman.md)<br>Navigation · `kalman` |

<a id="performance"></a>

## Assess performance

| [Pareto scatter plot](cases/tradeoff.md) | [Empirical CDF](cases/ecdf.md) | [Residual plot](cases/residuals.md) |
| :--- | :--- | :--- |
| [![Energy versus accuracy for eight models. A, B, D, F and H form the Pareto frontier.](../gallery/tradeoff/thumb.png)](cases/tradeoff.md) | [![Step curves for 120 requests per service. Within 40 ms, Edge completes 98% and Cloud completes 56%.](../gallery/ecdf/thumb.png)](cases/ecdf.md) | [![Forty residuals form an arch, mostly negative at both ends and positive in the middle of the fitted range.](../gallery/residuals/thumb.png)](cases/residuals.md) |
| [Which models are on the energy–accuracy frontier?](cases/tradeoff.md)<br>Efficient inference · `tradeoff` | [What share of requests finish within a deadline?](cases/ecdf.md)<br>Service performance · `ecdf` | [Does a straight calibration line miss a pattern?](cases/residuals.md)<br>Analytical chemistry · `residuals` |

<a id="design"></a>

## Explain an experiment

| [Shared-scale heatmaps](cases/heatmaps.md) | [Aligned response panels](cases/panels.md) | [Count flowchart](cases/flow.md) |
| :--- | :--- | :--- |
| [![Two heatmaps share a −3 to +3 °C scale. The largest warm anomaly is at the Inlet surface in July.](../gallery/heatmaps/thumb.png)](cases/heatmaps.md) | [![Across five light levels, mean chlorophyll declines while mean biomass rises. Each level has six plants.](../gallery/panels/thumb.png)](cases/panels.md) | [![Of 240 specimens, 15 fail QC and 11 fail the assay, leaving 214 for analysis.](../gallery/flow/thumb.png)](cases/flow.md) |
| [Where and when do temperature anomalies differ?](cases/heatmaps.md)<br>Aquatic science · `heatmaps` | [How do chlorophyll and biomass vary with light?](cases/panels.md)<br>Plant physiology · `panels` | [How many specimens reached the final analysis?](cases/flow.md)<br>Laboratory methods · `flow` |

## Browse by field

[Analytical chemistry](cases/residuals.md) · [Aquatic science](cases/heatmaps.md) · [Behavioral science](cases/paired.md) · [Clinical research](cases/intervals.md) · [Efficient inference](cases/tradeoff.md) · [Hydrology](cases/outage.md) · [Laboratory methods](cases/flow.md) · [Machine learning](cases/band.md) · [Materials science](cases/box.md) · [Navigation](cases/kalman.md) · [Plant physiology](cases/panels.md) · [Service performance](cases/ecdf.md)
