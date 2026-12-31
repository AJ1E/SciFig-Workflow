# Reading positive and negative anomalies in grayscale

[Home](../README.md) · [Heatmap example](cases/heatmaps.md) · [Color scales](styles.md) · [简体中文](accessibility.zh-CN.md)

At the Basin surface, March is **−1.82 °C** and August is **+1.97 °C** relative to the reference. Both cells in the [color figure](../gallery/heatmaps/figure.png) become the same gray (144 out of 255) in our luminance conversion. For monochrome printing, use the [signed PNG](../assets/heatmaps-print.png). It gives these cells different grays (217 and 47) and prints both values.

[![Monthly temperature anomalies by depth at Inlet and Basin. Inlet surface values span −2.44 °C in January to +2.76 °C in July. In Basin, the largest positive surface anomaly is +1.97 °C in August.](../assets/heatmaps-print.png)](../assets/heatmaps-print.png)

Both panels share a −3 to +3 °C scale. Read each row from January to December. Depth increases downward from 0 to 25 m. Darker fills indicate higher anomalies. The jump in shading around zero makes sign changes stand out and **exaggerates small differences across zero**. Use the numbers to compare magnitudes.

The [synthetic CSV](../gallery/heatmaps/data.csv) gives all 144 values as text. At Basin, 10 m, June (−0.01 °C) and December (stored as `-0.0`) share RGB (248, 248, 245) even in the original. The print edition shows December as **0.00**, meaning no departure at the recorded precision.

## How often do opposite signs look alike?

We paired every negative cell with every positive cell, excluding zero. That gives 73 × 70 = 5,110 comparisons, counting repeated values at different locations. The table shows the minimum and median distance between fills in CAM02-UCS, the count below 5 and the count with identical 8-bit colors. Smaller distances indicate closer colors. The cutoff is a comparison aid with no universal visibility threshold.

| View | Minimum | Median | Below 5 | Identical |
| --- | ---: | ---: | ---: | ---: |
| Original | 1.68 | 35.58 | 26 | 0 |
| Grayscale conversion | 0.00 | 10.87 | 1,276 | 49 |
| Protan simulation | 1.20 | 28.60 | 48 | 0 |
| Deutan simulation | 1.28 | 32.29 | 29 | 0 |
| Tritan simulation | 2.36 | 38.88 | 17 | 0 |
| Signed print edition | 34.27 | 50.40 | 0 | 0 |

The [script](../tools/print_proof.py) transforms the full gallery PNG, then samples cell centers. Grayscale uses linearized sRGB luminance (0.2126 R + 0.7152 G + 0.0722 B), encoded back to sRGB. The three [Colorspacious simulations](https://colorspacious.readthedocs.io/en/latest/tutorial.html) use the Machado model at severity 100, clipped to sRGB and rounded to 8 bits. For the print edition the script samples each fill outside its number. The lowest [nominal contrast ratio](https://www.w3.org/TR/WCAG22/#dfn-contrast-ratio) between a cell’s text and fill is **6.25:1**, excluding antialiased edges.

These are digital checks on one dataset. They cannot predict individual perception, ink spread or printer settings. Print at **182.88 × 111.76 mm** (2160 × 1320 pixels at 300 dpi) to retain 8.64 pt cell labels. Check the signs and decimals on paper before reducing the figure.

## Rebuild and verify

In a fresh Python 3.12 environment, run from the unpacked source directory. These optional packages match the measurement run on Windows with Python 3.12.10.

```sh
python -m pip install matplotlib==3.11.2 numpy==2.6.0 Pillow==13.0.0 colorspacious==1.1.2
python tools/print_proof.py --out print-proof
```

Choose a new directory for each run. It receives `heatmaps-print.png`, `grayscale.png`, `protanomaly.png`, `deuteranomaly.png` and `tritanomaly.png`. The script checks both inputs against the [manifest](../gallery/heatmaps/manifest.json), verifies the grid, reopens the print PNG to check every label and fill, and tests the reported measurements. It targets this example’s data and pixel coordinates. A different layout or dataset requires new sampling coordinates or reference results.
