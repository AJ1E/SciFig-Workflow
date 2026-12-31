"""Compare one installed SciFig Workflow build with optional Matplotlib add-ons."""
import argparse
import csv
import hashlib
import json
import platform
import warnings
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import matplotlib as mpl

mpl.use("Agg")
import cmasher as cmr
import numpy as np
import scienceplots  # noqa: F401  Registers style names.
from colorspacious import cspace_convert
from matplotlib import style
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image
from tueplots import bundles

from scifig_workflow import workflow

DPI = 200
HEATMAPS = Path(__file__).resolve().parents[1] / "gallery" / "heatmaps" / "data.csv"
CASES = {
    "short": (88.9, ["A", "B", "C"]),
    "column": (88.9, ["Control", "Treatment A", "Treatment B"]),
    "narrow": (65, ["Control", "Treatment A", "Treatment B"]),
}
LABELS = {"xlabel": "Time (min)", "ylabel": "Response (mV)"}


def snapshot(fig, path):
    """Save the measured Agg buffer without a second layout pass or auto-crop."""
    fig.set_dpi(DPI)
    fig.canvas.draw()
    Image.fromarray(np.asarray(fig.canvas.buffer_rgba())).save(path)


def measure_lines(folder, name, width, data, fig):
    # Capture exactly the same data and domains, including the gap at 10 min.
    np.testing.assert_allclose(fig.get_size_inches(), [width / 25.4, 2.7])
    ax, = fig.axes
    for line, xy in zip(ax.lines, data.values(), strict=True):
        np.testing.assert_allclose(line.get_xydata(), xy)
    ax.set(xlim=(-1, 21), ylim=(0, 8))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        snapshot(fig, folder / f"{name}.png")
    renderer = fig.canvas.get_renderer()
    legend = ax.get_legend()
    box = legend.get_window_extent(renderer)
    frame = fig.bbox

    def overhang(bounds):
        outside = max(0, frame.x0 - bounds.x0, bounds.x1 - frame.x1,
                      frame.y0 - bounds.y0, bounds.y1 - frame.y1)
        return round(outside * 25.4 / DPI, 2)

    labels = legend.get_texts()
    if ["".join(t.get_text().split()) for t in labels] != ["".join(s.split()) for s in data]:
        raise ValueError("Legend labels changed.")
    text = labels + ax.get_xticklabels() + ax.get_yticklabels() + [ax.xaxis.label, ax.yaxis.label]
    return {
        "name": name,
        "legend_pt": labels[0].get_fontsize(),
        "min_text_pt": min(t.get_fontsize() for t in text if t.get_visible() and t.get_text()),
        "legend_columns": len({round(t.get_window_extent(renderer).x0, 1) for t in labels}),
        "legend_lines": [t.get_text().count("\n") + 1 for t in labels],
        "legend_width_mm": round(box.width * 25.4 / DPI, 2),
        "legend_overhang_mm": overhang(box),
        "legend_text_overhang_mm": max(overhang(t.get_window_extent(renderer)) for t in labels),
        "axes_mm": [round(d * 25.4 / DPI, 2) for d in (ax.bbox.width, ax.bbox.height)],
        "warnings": sorted(set(str(w.message) for w in caught)),
    }


def lines(folder, width, names):
    folder.mkdir()
    data = {name: [(t, y + i) for t, y in zip(range(0, 21, 5), (1, 2, 3, 2, 4))]
            for i, name in enumerate(names)}
    data[names[0]][2] = (10, np.nan)
    source = folder / "lines.csv"
    with source.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["time", "response", "group"])
        for label, xy in data.items():
            writer.writerows((t, y if np.isfinite(y) else "", label) for t, y in xy)

    rows = []
    settings = {"matplotlib": {}, "science": ["science", "no-latex"],
                "tueplots": bundles.neurips2024(usetex=False)}
    for name, params in settings.items():
        with style.context(params, after_reset=True), mpl.rc_context({"font.family": "DejaVu Sans"}):
            for columns in (3, 1):
                fig = Figure(figsize=(width / 25.4, 2.7), layout="constrained")
                FigureCanvasAgg(fig)
                ax = fig.subplots()
                for label, xy in data.items():
                    ax.plot(*zip(*xy), marker="o", ms=4.5, label=label)
                ax.set(**LABELS)
                ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.01), ncols=columns)
                rows.append(measure_lines(folder, f"{name}-{columns}", width, data, fig))

    # Keep the installed CSV reader, plot code and legend policy. Replace only the
    # private export hook so the same in-memory measurement runs inside canvas().
    def capture(fig, *args, **kwargs):
        rows.append(measure_lines(folder, "scifig", width, data, fig))

    with patch.object(workflow, "save", capture):
        workflow.plot(source, x="time", y="response", group="group", width_mm=width,
                      theme="paper", dpi=DPI, out=folder, **LABELS)
    return rows


def colors(folder):
    raw = HEATMAPS.read_bytes()
    data = workflow.case_table(raw, workflow.make_data("heatmaps", 42)[0])
    rows = []
    for name, cmap in [("matplotlib", mpl.colormaps["RdBu_r"].resampled(257)),
                       ("cmasher", cmr.fusion_r), ("scifig", None)]:
        with workflow.canvas(182.88) as fig:
            workflow.draw("heatmaps", data, fig)
            np.testing.assert_allclose(fig.get_size_inches(), [7.2, 4.4])
            for ax in fig.axes[:2]:
                mesh = ax.collections[0]
                if cmap is not None:
                    mesh.set_cmap(cmap)
                np.testing.assert_equal(mesh.get_clim(), (-3, 3))
            snapshot(fig, folder / f"heatmaps-{name}.png")
            cmap = mesh.get_cmap()
            rgb = cmap(np.linspace(0, 1, 61))[:, :3]
            jab = cspace_convert(rgb, "sRGB1", "CAM02-UCS")
            steps = np.linalg.norm(np.diff(jab, axis=0), axis=1)
            rows.append({
                "name": name, "map": cmap.name, "levels": cmap.N,
                "lightness": jab[::30, 0].round(2).tolist(),
                "step_cv": round(float(steps.std() / steps.mean()), 4),
                "mean_step": round(float(steps.mean()), 3),
            })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New output directory")
    folder = parser.parse_args().out
    folder.mkdir(parents=True)
    packages = ["scifig-workflow", "matplotlib", "numpy", "Pillow", "SciencePlots",
                "tueplots", "CMasher", "colorspacious"]
    report = {
        "python": platform.python_version(), "system": platform.system(), "dpi": DPI,
        "versions": {p: version(p) for p in packages},
        "lines": {case: {"width_mm": width, "rows": lines(folder / case, width, names)}
                  for case, (width, names) in CASES.items()},
        "heatmaps_sha256": hashlib.sha256(HEATMAPS.read_bytes()).hexdigest(),
        "colors": colors(folder),
    }
    result = json.dumps(report, indent=2, allow_nan=False)
    (folder / "results.json").write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
