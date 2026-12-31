# Fitting a legend and choosing a color scale

[Home](../README.md) · [Other comparisons](comparison.md) · [简体中文](styles.zh-CN.md)

At 65 mm, a single legend column kept all three labels on the page in each Matplotlib preset tested. SciFig 0.2.0 made that choice automatically for these labels. For the two-site heatmap, CMasher gave the most consistent color steps among the three maps sampled. Both observations depend on the inputs below.

## Reproduce the comparison

Use a fresh [environment](install.md) in the **0.2.0 source directory**. Keep the same script and data while changing the installed SciFig version. Choose new output directories for another run.

```sh
python -m pip install -r tools/style-requirements.txt https://github.com/AJ1E/SciFig-Workflow/releases/download/v0.1.0/scifig_workflow-0.1.0-py3-none-any.whl
python tools/style_benchmark.py --out style-old
python -m pip install .
python -m pip check
python tools/style_benchmark.py --out style-current
```

The [script](../tools/style_benchmark.py) writes PNGs, synthetic line CSVs and `results.json` with versions, measurements, draw warnings and the heatmap input digest. These runs used Windows, Python 3.12.10, [Matplotlib](https://matplotlib.org/) 3.11.2, NumPy 2.6.0 and Pillow 13.0.0. [Measurement dependencies](../tools/style-requirements.txt) are separate from the core install. Different renderers or font builds can move the boundaries.

## Three lines on one column

All panels are 68.58 mm tall, drawn with Agg at 200 dpi, DejaVu Sans and constrained layout. The same 15 rows include one gap at 10 minutes. The axes span −1 to 21 min and 0 to 8 mV. The script checks each line against the input, including the gap. It measures the installed SciFig `plot` renderer with the `paper` theme by replacing its private export hook. This isolates drawing before file export. PNGs come directly from the measured buffer.

We put the legend above the axes. The Matplotlib examples use explicit three-column and one-column layouts. The presets do not choose these column counts. SciFig uses its own spacing, symbols and legend logic. SciencePlots uses `science` with `no-latex`, and tueplots uses `neurips2024(usetex=False)`. Fixing family and dimensions overrides the presets’ font choices and default sizes of 3.5 × 2.625 and 5.5 × 3.399 inches respectively. Buffer capture also bypasses the SciencePlots tight crop.

The labels are **Control**, **Treatment A** and **Treatment B**. Overhang is the largest distance that the legend box extends past any page edge, in mm. Columns and overhang follow the order 88.9 mm / 65 mm. The final column measures the plotting rectangle at 65 mm.

| Renderer | Columns | Legend pt | Overhang 88.9 | Overhang 65 | Axes W × H (mm) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Matplotlib | 3 | 10 | 6.96 | 18.91 | 10.43 × 46.89 |
| SciencePlots | 3 | 10 | 6.96 | 18.91 | 10.43 × 48.12 |
| tueplots | 3 | 7 | 0 | 2.98 | 34.24 × 50.75 |
| Matplotlib | 1 | 10 | 0 | 0 | 53.19 × 36.47 |
| SciencePlots | 1 | 10 | 0 | 0 | 54.42 × 37.69 |
| tueplots | 1 | 7 | 0 | 0 | 54.30 × 43.42 |
| SciFig 0.1.0 | 3 | 10 | 6.96 | 18.91 | 10.43 × 46.89 |
| SciFig 0.2.0 | 2 / 1 | 10 | 0 | 0 | 53.19 × 38.44 |

- With short labels A, B and C at 88.9 mm, all layouts fit. SciFig 0.2.0 used three columns. Switching to long labels left 43.73 mm of axes height instead of 49.02 mm.
- At 65 mm, three columns triggered constrained-layout warnings for plain Matplotlib, SciencePlots and SciFig 0.1.0. The text itself crossed the edge by 17.50 mm. The 7 pt tueplots legend crossed by 1.99 mm with no layout warning. A manual single column cost 7.33 mm of axes height for tueplots.
- A zero overhang only checks this box. Inspect long names, titles and tick labels at final size. In a separate 65 mm check with two groups, SciFig 0.2.0 wrapped **Sensor with temperature compensation** at spaces. The unbroken identifier `Reference_Sensor_Control_Group_v2` still triggered `text_clipped`. Shorten the name or widen the figure.

## Equal increments in temperature

The [same 144 cells](../gallery/heatmaps/data.csv) use two panels at 182.88 × 111.76 mm. Only the colormap changes. Both panels and the colorbar share −3 to +3 °C. Sample 61 equally spaced values including zero, convert sRGB to CAM02-UCS with colorspacious 1.1.2, and take Euclidean distances between neighbors. Step CV is the population standard deviation of the 60 distances divided by their mean. J′ is model lightness.

| Map | Levels | J′ at −3 / 0 / +3 | Mean step | Step CV |
| --- | ---: | ---: | ---: | ---: |
| Matplotlib `RdBu_r` | 257 | 21.44 / 97.68 / 24.25 | 2.945 | 0.2359 |
| CMasher `fusion_r` | 511 | 10.00 / 100.00 / 10.00 | 3.931 | 0.0588 |
| SciFig `anomaly` (0.1.0, 0.2.0) | 257 | 30.67 / 97.91 / 41.16 | 2.428 | 0.1369 |

Lower CV indicates more even steps at this sampling interval. CMasher also has more levels and a wider lightness range here. This test includes quantization effects and cannot predict legibility after printing or for every color vision deficiency. Near-white cells at zero can blend into the white grid. Keep the numerical colorbar.

## Optional tools and cost

Licenses and requirements were checked in the installed wheels. The byte counts sum recorded file sizes for each distribution, excluding its dependencies and unrecorded caches.

| Source | License | Direct dependencies on Python 3.12 | Bytes |
| --- | --- | --- | ---: |
| [SciencePlots 2.2.2](https://github.com/garrettj403/SciencePlots) | MIT | Matplotlib | 44,069 |
| [tueplots 0.2.6](https://github.com/pnkraemer/tueplots) | MIT | Matplotlib, NumPy | 75,005 |
| [CMasher 1.9.4](https://github.com/1313e/CMasher) | BSD-3-Clause | Matplotlib ≥3.6, NumPy ≥1.23.2, [colorspacious](https://pypi.org/project/colorspacious/1.1.2/) ≥1.1.2 | 757,986 |

CMasher also requires typing-extensions ≥4.4 below Python 3.12. Colorspacious 1.1.2 (MIT) adds 111,677 recorded bytes and depends on NumPy. The other two add-ons use packages already required by SciFig. The example below avoids TeX. Enabling it requires a working TeX installation.

For your own Matplotlib code, select a preset inside a context, pass a colormap directly and call [`audit_figure`](checks.md). SciFig’s CSV renderer sets its own style. Importing the optional packages registers their styles or maps in the Python process. No upstream color tables or style files are bundled here.

```python
import cmasher as cmr
import matplotlib as mpl
import scienceplots
from matplotlib import style
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scifig_workflow import audit_figure
from tueplots import bundles

for tag, preset in [("science", ["science", "no-latex"]),
                    ("tue", bundles.neurips2024(usetex=False))]:
    with style.context(preset, after_reset=True), mpl.rc_context(
        {"font.family": "DejaVu Sans", "savefig.bbox": None}
    ):
        fig = Figure(figsize=(3.5, 2.7), layout="constrained")
        FigureCanvasAgg(fig)
        ax = fig.subplots()
        image = ax.imshow([[-2, -1, 0], [1, 2, 3]], cmap=cmr.fusion_r, vmin=-3, vmax=3)
        fig.colorbar(image, ax=ax, label="Anomaly (°C)")
        print(tag, audit_figure(fig))
        fig.savefig(f"{tag}.png", dpi=200)
```
