# SciFig Workflow · Figure gallery

[Home](../README.md) · [Tutorial](tutorial.md) · [Compare styles](comparison.md) · [简体中文](gallery.zh-CN.md)

Choose a question or preview to open a worked example with code, data and downloadable figures. All 21 examples use synthetic data generated with seed 42.

[Compare groups](#groups) · [Follow change over time](#time) · [Assess performance](#performance) · [Examine measurements](#measurements) · [Explain an experiment](#design) · [Study populations](#society) · [Browse by field](#fields)

<a id="groups"></a>

## Compare groups

| [Dot and interval plot](cases/intervals.md) | [Paired slope chart](cases/paired.md) |
| :--- | :--- |
| [![Six differences with 95% intervals. Pain relief shows the largest difference at +15.2 percentage points.](../gallery/intervals/thumb.png)](cases/intervals.md) | [![Paired reaction times in milliseconds. Ten lines fall after the intervention and two rise.](../gallery/paired/thumb.png)](cases/paired.md) |
| [How much do event rates differ by outcome?](cases/intervals.md)<br>Clinical research · `intervals` | [How many participants reacted faster afterward?](cases/paired.md)<br>Behavioral science · `paired` |

| [Box plot with points](cases/box.md) | [Density plot with rugs](cases/density.md) |
| :--- | :--- |
| [![Thickness for 20 specimens per process. Spray has the highest median, followed by Dip and Spin.](../gallery/box/thumb.png)](cases/box.md) | [![Each tool has 90 parts. Tool A shows one peak below target. Tool B shows two peaks above target.](../gallery/density/thumb.png)](cases/density.md) |
| [How does film thickness vary by process?](cases/box.md)<br>Materials science · `box` | [Which tool shows two clusters of deviations?](cases/density.md)<br>Manufacturing · `density` |

<a id="time"></a>

## Follow change over time

| [Mean and SD band](cases/band.md) | [Gapped time series](cases/outage.md) |
| :--- | :--- |
| [![Accuracy rises and levels off across eight trials. A band shows the mean ±1 sample standard deviation.](../gallery/band/thumb.png)](cases/band.md) | [![Hourly river temperatures over 72 hours with no line across missing hours 30 through 38.](../gallery/outage/thumb.png)](cases/outage.md) |
| [How much do training runs vary at each epoch?](cases/band.md)<br>Machine learning · `band` | [When did river monitoring lose observations?](cases/outage.md)<br>Hydrology · `outage` |

| [Time-colored trajectory](cases/trajectory.md) | [Position error traces](cases/kalman.md) |
| :--- | :--- |
| [![Over 120 minutes the drifter traces two loops while drifting east. A circle marks the start and a square marks the end.](../gallery/trajectory/thumb.png)](cases/trajectory.md) | [![GNSS noise rises from 40 to 79 seconds in the upper panel. Below, the adaptive filter generally has smaller errors during this period.](../gallery/kalman/thumb.png)](cases/kalman.md) |
| [Where did the drifter loop back?](cases/trajectory.md)<br>Oceanography · `trajectory` | [How do two filters respond when GNSS quality drops?](cases/kalman.md)<br>Navigation · `kalman` |

<a id="performance"></a>

## Assess performance

| [Pareto scatter plot](cases/tradeoff.md) | [Empirical CDF](cases/ecdf.md) |
| :--- | :--- |
| [![Energy versus accuracy for eight models. A, B, D, F and H form the Pareto frontier.](../gallery/tradeoff/thumb.png)](cases/tradeoff.md) | [![Step curves for 120 requests per service. Within 40 ms, Edge completes 98% and Cloud completes 56%.](../gallery/ecdf/thumb.png)](cases/ecdf.md) |
| [Which models are on the energy–accuracy frontier?](cases/tradeoff.md)<br>Efficient inference · `tradeoff` | [What share of requests finish within a deadline?](cases/ecdf.md)<br>Service performance · `ecdf` |

| [Log–log error plot](cases/convergence.md) | [Residual plot](cases/residuals.md) |
| :--- | :--- |
| [![Across eight time steps, Euler has a fitted log–log slope of 1.02 and midpoint has a slope of 2.04.](../gallery/convergence/thumb.png)](cases/convergence.md) | [![Forty residuals form an arch, mostly negative at both ends and positive in the middle of the fitted range.](../gallery/residuals/thumb.png)](cases/residuals.md) |
| [How quickly does error fall as the step shrinks?](cases/convergence.md)<br>Numerical analysis · `convergence` | [Does a straight calibration line miss a pattern?](cases/residuals.md)<br>Analytical chemistry · `residuals` |

<a id="measurements"></a>

## Examine measurements

| [Bland–Altman plot](cases/agreement.md) | [Correlation matrix](cases/correlation.md) |
| :--- | :--- |
| [![Across 64 pairs, gauge B reads 1.29 kPa higher on average. The limits of agreement are about −0.84 and +3.41 kPa.](../gallery/agreement/thumb.png)](cases/agreement.md) | [![Across 80 days, temperature correlates positively with sunshine at 0.87 and negatively with humidity at −0.91.](../gallery/correlation/thumb.png)](cases/correlation.md) |
| [How far apart are paired pressure readings?](cases/agreement.md)<br>Metrology · `agreement` | [Which weather variables move together?](cases/correlation.md)<br>Meteorology · `correlation` |

| [Waveform and spectrum](cases/spectrum.md) | [Shared-scale heatmaps](cases/heatmaps.md) |
| :--- | :--- |
| [![A one-second record sampled at 256 Hz has a dominant peak at 12 Hz and a smaller peak at 36 Hz.](../gallery/spectrum/thumb.png)](cases/spectrum.md) | [![Two heatmaps share a −3 to +3 °C scale. The largest warm anomaly is at the Inlet surface in July.](../gallery/heatmaps/thumb.png)](cases/heatmaps.md) |
| [Which frequencies dominate the vibration?](cases/spectrum.md)<br>Vibration analysis · `spectrum` | [Where and when do temperature anomalies differ?](cases/heatmaps.md)<br>Aquatic science · `heatmaps` |

<a id="design"></a>

## Explain an experiment

| [Count flowchart](cases/flow.md) | [Aligned response panels](cases/panels.md) |
| :--- | :--- |
| [![Of 240 specimens, 15 fail QC and 11 fail the assay, leaving 214 for analysis.](../gallery/flow/thumb.png)](cases/flow.md) | [![Across five light levels, mean chlorophyll declines while mean biomass rises. Each level has six plants.](../gallery/panels/thumb.png)](cases/panels.md) |
| [How many specimens reached the final analysis?](cases/flow.md)<br>Laboratory methods · `flow` | [How do chlorophyll and biomass vary with light?](cases/panels.md)<br>Plant physiology · `panels` |

| [Gantt chart](cases/schedule.md) |
| :--- |
| [![Seven tasks span 82 minutes. Frame cutting, board flashing and sensor checks overlap from minute 10 until minute 19.](../gallery/schedule/thumb.png)](cases/schedule.md) |
| [Which assembly tasks run in parallel?](cases/schedule.md)<br>Production planning · `schedule` |

<a id="society"></a>

## Study populations

| [Diverging Likert bars](cases/survey.md) | [Lorenz curves](cases/lorenz.md) |
| :--- | :--- |
| [![Of 300 responses per item, 229 agree or strongly agree about stop access. Seat availability has only 74 favorable responses.](../gallery/survey/thumb.png)](cases/survey.md) | [![The East curve bows farther below equality. Its Gini coefficient is 0.528, compared with 0.192 for West.](../gallery/lorenz/thumb.png)](cases/lorenz.md) |
| [Which service features draw the most agreement?](cases/survey.md)<br>Transport surveys · `survey` | [Which district has more concentrated income?](cases/lorenz.md)<br>Economics · `lorenz` |

<a id="fields"></a>

## Browse by field

[Analytical chemistry](cases/residuals.md) · [Aquatic science](cases/heatmaps.md) · [Behavioral science](cases/paired.md) · [Clinical research](cases/intervals.md) · [Economics](cases/lorenz.md) · [Efficient inference](cases/tradeoff.md) · [Hydrology](cases/outage.md) · [Laboratory methods](cases/flow.md) · [Machine learning](cases/band.md) · [Manufacturing](cases/density.md) · [Materials science](cases/box.md) · [Meteorology](cases/correlation.md) · [Metrology](cases/agreement.md) · [Navigation](cases/kalman.md) · [Numerical analysis](cases/convergence.md) · [Oceanography](cases/trajectory.md) · [Plant physiology](cases/panels.md) · [Production planning](cases/schedule.md) · [Service performance](cases/ecdf.md) · [Transport surveys](cases/survey.md) · [Vibration analysis](cases/spectrum.md)
