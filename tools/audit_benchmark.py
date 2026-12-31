"""Run 120 paired live-figure & PDF audit probes (dev=80, holdout=40) and rebuild 12 gallery cases.

One prediction per figure/PDF: any warning or error counts as positive; manual prompts do not.
Dev (80 pairs = 160 specimens) and holdout (40 pairs = 80 specimens) cover 16 distinct defect
categories with varied aspect ratios, layouts, scales, and geometries (no duplicates).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree

import matplotlib as mpl
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.transforms import Bbox
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

from scifig_workflow import audit_figure, gallery, inspect_file, plot

CASES = (
    "intervals", "paired", "tradeoff", "band", "outage", "ecdf",
    "box", "residuals", "heatmaps", "kalman", "flow", "panels",
)


def _fig(figsize=(4, 3), dpi=120, layout=None):
    fig = Figure(figsize=figsize, dpi=dpi, layout=layout)
    FigureCanvasAgg(fig)
    return fig


def _make_pdf_with_raster(path: Path, *, width_pt: float, height_pt: float,
                          img_w: int, img_h: int, draw_w_pt: float, draw_h_pt: float,
                          rotate: int = 0, use_form: bool = False,
                          pages: int = 1, vector_only: bool = False):
    writer = PdfWriter()
    for p_idx in range(pages):
        page = writer.add_blank_page(width=width_pt, height=height_pt)
        if rotate:
            page.rotate(rotate)
        if vector_only:
            continue
        is_target = (p_idx == pages - 1)
        pw = img_w if is_target else max(img_w, int(round(draw_w_pt / 72.0 * 320)))
        ph = img_h if is_target else max(img_h, int(round(draw_h_pt / 72.0 * 320)))
        image = DecodedStreamObject()
        image.update({
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(pw),
            NameObject("/Height"): NumberObject(ph),
            NameObject("/ColorSpace"): NameObject("/DeviceGray"),
            NameObject("/BitsPerComponent"): NumberObject(8),
        })
        image.set_data(bytes(min(pw * ph, 4096)) if pw * ph <= 4096 else b"\x80" * (pw * ph))
        if use_form:
            form = DecodedStreamObject()
            form[NameObject("/Subtype")] = NameObject("/Form")
            form[NameObject("/Resources")] = DictionaryObject({
                NameObject("/XObject"): DictionaryObject({NameObject("/img0"): writer._add_object(image)})
            })
            form.set_data(f"{draw_w_pt:.4f} 0 0 {draw_h_pt:.4f} 0 0 cm /img0 Do".encode("ascii"))
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/XObject"): DictionaryObject({NameObject("/frm0"): writer._add_object(form)})
            })
            stream = DecodedStreamObject()
            stream.set_data(b"q 1 0 0 1 12 12 cm /frm0 Do Q")
        else:
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/XObject"): DictionaryObject({NameObject("/img0"): writer._add_object(image)})
            })
            stream = DecodedStreamObject()
            stream.set_data(f"q {draw_w_pt:.4f} 0 0 {draw_h_pt:.4f} 12 12 cm /img0 Do Q".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as handle:
        writer.write(handle)


# ---------------------------------------------------------------------------
# 16 category builders: each takes (variant_idx, bad) -> Figure (or writes PDF)
# Dev uses variant_idx 0..4 (5 pairs/cat = 80 dev pairs).
# Holdout uses variant_idx 5..6 or 5..7 (40 holdout pairs total).
# ---------------------------------------------------------------------------

def _cat_text_overlap(v: int, bad: bool) -> Figure:
    centre = dict(ha="center", va="center")
    if v == 0:  # Original v0.2.0 'overlap' probe
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.text(0.4, 0.5, "Control", **centre)
        ax.text(0.48 if bad else 0.7, 0.5, "Treated", **centre)
    elif v == 1:
        fig = _fig((4.6, 2.8), 110, layout="constrained")
        ax = fig.subplots()
        ax.set_xlim(-0.7, 2.7)
        ax.set_xticks([0, 1, 2], ["Untreated baseline", "First intervention", "Second intervention"])
        if not bad:
            for lbl in ax.get_xticklabels():
                lbl.set_rotation(40)
                lbl.set_ha("right")
    elif v == 2:
        fig = _fig((5.0, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 10), ylim=(0, 10))
        ax.text(5.0, 5.0, "Phase A peak", **centre)
        ax.text(5.0, 5.25 if bad else 7.6, "Phase B peak", **centre)
    elif v == 3:
        fig = _fig((4.2, 2.6), 120)
        ax = fig.subplots()
        fig.subplots_adjust(top=0.80)
        ax.set_title("Sensor response profile", pad=6)
        fig.suptitle("Experiment summary", y=0.84 if bad else 0.97)
    elif v == 4:
        fig = _fig((4.8, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.text(0.45, 0.50, "Condition alpha", rotation=35, **centre)
        ax.text(0.50 if bad else 0.78, 0.52 if bad else 0.72, "Condition beta", rotation=35, **centre)
    elif v == 5:  # holdout
        fig = _fig((5.4, 2.8), 110)
        a1, a2 = fig.subplots(1, 2)
        fig.subplots_adjust(wspace=0.06 if bad else 0.42)
        a1.set(xlim=(0, 1), ylim=(0, 1))
        a2.set(xlim=(0, 1), ylim=(0, 1), yticks=[0, 0.5, 1])
        a2.set_yticklabels(["0.0000", "0.5000", "1.0000"])
        a1.text(0.95, 0.5, "Right note", ha="left" if bad else "right", va="center")
    elif v == 6:  # holdout
        fig = _fig((3.8, 2.6), 120, layout="constrained")
        ax = fig.subplots()
        xs = [0, 1, 2, 3]
        ax.set(xlim=(-0.6, 3.6), ylim=(0, 12))
        for x_i, lbl in zip(xs, ["10.2±0.4", "10.5±0.5", "10.8±0.3", "10.9±0.4"]):
            ax.text(x_i, 6.0 if bad else (4.0 + 3.5 * (x_i % 2)), lbl, fontsize=13 if bad else 8.5, **centre)
    else:  # v == 7 holdout
        fig = _fig((5.2, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.plot([0, 1], [0.1, 0.2], label="Baseline series")
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.legend(loc="upper right")
        ax.text(0.84 if bad else 0.25, 0.88 if bad else 0.72, "Measured peak", **centre)
    return fig


def _cat_text_clipped(v: int, bad: bool) -> Figure:
    centre = dict(ha="center", va="center")
    if v == 0:  # Original 'page_clip'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        fig.text(0.97 if bad else 0.5, 0.94, "Experiment", **centre)
    elif v == 1:  # Original 'axes_clip'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.text(0.98 if bad else 0.75, 0.5, "Endpoint", clip_on=True, **centre)
    elif v == 2:
        fig = _fig((4.5, 2.8), 110)
        fig.subplots()
        fig.text(0.01 if bad else 0.30, 0.5, "Calibration curve", **centre)
    elif v == 3:
        fig = _fig((4.8, 3.0), 100)
        fig.subplots()
        fig.subplots_adjust(bottom=0.20)
        fig.text(0.5, -0.01 if bad else 0.05, "Source: field array", **centre)
    elif v == 4:
        fig = _fig((4.2, 2.8), 120)
        ax = fig.subplots()
        ax.set_title("Acoustic Attenuation", y=1.18 if bad else 1.02)
    elif v == 5:  # holdout
        fig = _fig((4.4, 4.2), 110, layout="constrained")
        top, _ = fig.subplots(2, 1)
        top.set(xlim=(0, 10), ylim=(0, 10))
        top.text(9.85 if bad else 6.5, 5.0, "Threshold", clip_on=True, **centre)
    elif v == 6:  # holdout
        fig = _fig((4.6, 3.0), 120)
        fig.subplots()
        fig.text(0.5, 0.98 if bad else 0.78, "Peak Response", rotation=55, **centre)
    else:  # v == 7 holdout
        fig = _fig((4.0, 3.0), 100)
        text = fig.text(0.5, 0.5, "Station ID", clip_on=bad, **centre)
        if bad:
            text.set_clip_box(Bbox.from_bounds(-180, -180, 60, 60))
    return fig


def _cat_low_contrast(v: int, bad: bool) -> Figure:
    centre = dict(ha="center", va="center")
    if v == 0:  # Original 'faint'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.text(0.5, 0.5, "Threshold", color="0.91" if bad else "0.2", **centre)
    elif v == 1:
        fig = _fig((4.5, 3.0), 110, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.text(0.5, 0.5, "Optimal zone", color="#f2ea55" if bad else "#1b354e", **centre)
    elif v == 2:
        fig = _fig((4.4, 2.9), 100, layout="constrained")
        ax = fig.subplots()
        ax.set_facecolor("#1e2530")
        ax.text(0.5, 0.5, "Night signal", color="#303845" if bad else "#f2f5f8", **centre)
    elif v == 3:
        fig = _fig((4.8, 3.0), 120, layout="constrained")
        ax = fig.subplots()
        ax.set_facecolor("#e5f3fa")
        ax.text(0.5, 0.5, "Marine layer", color="#bfe2f2" if bad else "#0c4a6e", **centre)
    elif v == 4:
        fig = _fig((3.8, 2.8), 110, layout="constrained")
        ax = fig.subplots()
        ax.text(0.5, 0.5, "Watermark", color="#111111", alpha=0.14 if bad else 0.95, **centre)
    elif v == 5:  # holdout
        fig = _fig((5.0, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.set_facecolor("#fff7f5")
        ax.text(0.5, 0.5, "Reference", color="#f4c7cf" if bad else "#7a1d32", **centre)
    elif v == 6:  # holdout
        fig = _fig((4.8, 2.7), 110, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 10), ylim=(0, 10))
        ax.tick_params(axis="x", labelcolor="#d9d9d9" if bad else "#202020")
    else:  # v == 7 holdout
        fig = _fig((4.2, 3.0), 120, layout="constrained")
        ax = fig.subplots()
        ax.set_facecolor("#49523e")
        ax.text(0.5, 0.5, "Canopy", color="#68725b" if bad else "#f5f7f2", **centre)
    return fig


def _cat_empty_colorbar(v: int, bad: bool) -> Figure:
    grid = np.arange(16).reshape(4, 4)
    if v == 0:  # Original 'empty_colorbar'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        im = ax.imshow(grid, extent=(0, 1, 0, 1))
        fig.colorbar(im, ax=ax).solids.set_visible(not bad)
    elif v == 1:
        fig = _fig((5.2, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        im = ax.imshow(np.linspace(-2, 2, 25).reshape(5, 5), cmap="RdBu_r")
        fig.colorbar(im, ax=ax, orientation="horizontal").solids.set_visible(not bad)
    elif v == 2:
        fig = _fig((4.6, 3.2), 100, layout="constrained")
        ax = fig.subplots()
        mesh = ax.pcolormesh(np.arange(36).reshape(6, 6), cmap="viridis")
        bar = fig.colorbar(mesh, ax=ax)
        if bad:
            bar.solids.set_alpha(0.0)
    elif v == 3:
        fig = _fig((4.4, 3.4), 120)
        ax = fig.subplots()
        im = ax.imshow(grid)
        cax = ax.inset_axes([0.08, 0.15, 0.06, 0.70])
        bar = fig.colorbar(im, cax=cax)
        if bad:
            bar.solids.set_visible(False)
    elif v == 4:
        fig = _fig((4.8, 3.0), 110, layout="constrained")
        ax = fig.subplots()
        im = ax.imshow(np.arange(20).reshape(4, 5), cmap="magma")
        bar = fig.colorbar(im, ax=ax)
        if bad:
            bar.solids.remove()
    elif v == 5:  # holdout
        fig = _fig((4.8, 4.4), 100, layout="constrained")
        a1, a2 = fig.subplots(2, 1)
        norm = mpl.colors.Normalize(0, 15)
        a1.imshow(grid, norm=norm)
        im2 = a2.imshow(grid[::-1], norm=norm)
        fig.colorbar(im2, ax=[a1, a2]).solids.set_visible(not bad)
    else:  # v == 6 holdout
        fig = _fig((5.6, 4.4), 100, layout="constrained")
        axes = fig.subplots(2, 2).ravel()
        norm = mpl.colors.Normalize(0, 15)
        for ax in axes:
            mesh = ax.pcolormesh(grid, norm=norm, cmap="cividis")
        bar = fig.colorbar(mesh, ax=axes.tolist())
        if bad:
            bar.solids.set_alpha(0.0)
    return fig


def _cat_missing_colorbar(v: int, bad: bool) -> Figure:
    grid = np.arange(16).reshape(4, 4)
    if v == 0:
        fig = _fig((4.2, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        im = ax.imshow(grid, cmap="viridis")
        if not bad:
            fig.colorbar(im, ax=ax)
    elif v == 1:
        fig = _fig((4.6, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        mesh = ax.pcolormesh(np.arange(25).reshape(5, 5), cmap="plasma")
        if not bad:
            fig.colorbar(mesh, ax=ax, orientation="horizontal")
    elif v == 2:
        fig = _fig((5.8, 2.8), 110, layout="constrained")
        a1, a2 = fig.subplots(1, 2)
        norm = mpl.colors.Normalize(0, 15)
        a1.imshow(grid, norm=norm)
        im = a2.imshow(grid.T, norm=norm)
        if not bad:
            fig.colorbar(im, ax=[a1, a2])
    elif v == 3:
        fig = _fig((4.0, 3.6), 120, layout="constrained")
        ax = fig.subplots()
        mesh = ax.pcolormesh(np.linspace(-3, 3, 36).reshape(6, 6), cmap="RdBu_r")
        if not bad:
            fig.colorbar(mesh, ax=ax)
    elif v == 4:
        fig = _fig((4.8, 4.2), 100, layout="constrained")
        a1, a2 = fig.subplots(2, 1)
        norm = mpl.colors.Normalize(0, 24)
        a1.imshow(np.arange(25).reshape(5, 5), norm=norm)
        im = a2.imshow(np.arange(25).reshape(5, 5)[::-1], norm=norm)
        if not bad:
            fig.colorbar(im, ax=[a1, a2])
    elif v == 5:  # holdout
        fig = _fig((5.2, 3.4), 100, layout="constrained")
        ax = fig.subplots()
        x = np.array([0, 1, 3, 6, 10])
        y = np.array([0, 2, 5, 9])
        mesh = ax.pcolormesh(x, y, np.arange(12).reshape(3, 4), cmap="cividis")
        if not bad:
            fig.colorbar(mesh, ax=ax)
    else:  # v == 6 holdout
        fig = _fig((5.6, 4.6), 100, layout="constrained")
        axes = fig.subplots(2, 2).ravel()
        norm = mpl.colors.Normalize(0, 15)
        for ax in axes:
            im = ax.imshow(grid, norm=norm, cmap="Blues")
        if not bad:
            fig.colorbar(im, ax=axes.tolist())
    return fig


def _cat_log_domain(v: int, bad: bool) -> Figure:
    if v == 0:  # Original 'log'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), xticks=[0, 0.5, 1])
        ax.set_yscale("log")
        ax.set_ylim(0.1, 10)
        ax.plot([0.2, 0.5, 0.8], [1, 0 if bad else 0.5, 2])
    elif v == 1:
        fig = _fig((4.6, 3.0), 110, layout="constrained")
        ax = fig.subplots()
        ax.set_yscale("log")
        ax.plot([1, 2, 3, 4], [2.0, -0.4 if bad else 0.4, 5.0, 12.0])
    elif v == 2:
        fig = _fig((4.8, 3.2), 100, layout="constrained")
        ax = fig.subplots()
        ax.set_xscale("log")
        ax.plot([0.0 if bad else 0.1, 1.0, 10.0, 100.0], [1, 3, 7, 15])
    elif v == 3:
        fig = _fig((4.4, 3.4), 120, layout="constrained")
        ax = fig.subplots()
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.plot([0.01, 0.1, 1.0], [-1e-3 if bad else 1e-3, 0.05, 0.8])
    elif v == 4:
        fig = _fig((5.2, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.set_yscale("log")
        ax.plot([1, 2, 3], [1, 4, 9], label="A")
        ax.plot([1, 2, 3], [2, 0.0 if bad else 0.25, 6], label="B")
    elif v == 5:  # holdout
        fig = _fig((6.0, 2.8), 110, layout="constrained")
        a1, a2 = fig.subplots(1, 2)
        a1.plot([1, 2, 3], [1, 2, 3])
        a2.set_yscale("log")
        a2.plot([1, 2, 3], [1.5, -2.0 if bad else 2.0, 18.0])
    else:  # v == 6 holdout
        fig = _fig((4.5, 2.9), 100, layout="constrained")
        ax = fig.subplots()
        ax.set_xscale("log")
        ax.plot([-1.0 if bad else 0.5, 2.0, 8.0, 32.0], [0.2, 0.5, 0.8, 0.95])
    return fig


def _cat_mark_outside(v: int, bad: bool) -> Figure:
    if v == 0:  # Original 'scatter_limits'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.scatter([0.2, 0.5, 0.8], [0.25, 0.5, 1.1 if bad else 0.9])
    elif v == 1:  # Original 'line_limits'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.plot([0.2, 0.5, 0.8], [0.25, 0.5, 1.1 if bad else 0.9], "o-")
    elif v == 2:
        fig = _fig((4.5, 2.8), 110, layout="constrained")
        ax = fig.subplots()
        ax.scatter([-0.2 if bad else 0.15, 0.5, 0.8], [0.3, 0.6, 0.4])
        ax.set(xlim=(0, 1), ylim=(0, 1))
    elif v == 3:
        fig = _fig((4.8, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.plot([1, 5, 11.2 if bad else 9.0], [2, 6, 4], "s-")
        ax.set(xlim=(0, 10), ylim=(0, 10))
    elif v == 4:
        fig = _fig((5.0, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        ax.scatter([10, 30, 50], [20, -6 if bad else 8, 70])
        ax.set(xlim=(0, 60), ylim=(0, 100))
    elif v == 5:  # holdout
        fig = _fig((4.6, 4.4), 100, layout="constrained")
        a1, a2 = fig.subplots(2, 1)
        a1.scatter([0.2, 0.8], [0.3, 0.7])
        a1.set(xlim=(0, 1), ylim=(0, 1))
        a2.scatter([0.3, 0.7], [0.4, 1.25 if bad else 0.8])
        a2.set(xlim=(0, 1), ylim=(0, 1))
    elif v == 6:  # holdout
        fig = _fig((5.4, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.plot([1, 2, 3], [2, 3, 4], "o-")
        ax.plot([1, 2, 4.6 if bad else 3.5], [1, 2, 3], "^--")
        ax.set(xlim=(0, 4), ylim=(0, 5))
    else:  # v == 7 holdout
        fig = _fig((4.4, 3.1), 120, layout="constrained")
        ax = fig.subplots()
        ax.scatter([1100, 1500, 2150 if bad else 1850], [10, 20, 30])
        ax.set(xlim=(1000, 2000), ylim=(0, 40))
    return fig


def _cat_mark_overlap(v: int, bad: bool) -> Figure:
    centre = dict(ha="center", va="center")
    box = dict(facecolor="white", edgecolor="0.7", pad=2)
    if v == 0:  # Original 'scatter_note'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.scatter([0.2, 0.5, 0.8], [0.25, 0.5, 0.25])
        ax.annotate("Peak", (0.5, 0.5 if bad else 0.7), bbox=box, **centre)
    elif v == 1:  # Original 'rotated_note'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.scatter([0.2, 0.5, 0.8], [0.25, 0.5, 0.25])
        xy = (0.5, 0.5) if bad else (0.43, 0.6)
        ax.annotate("Measurement", xy, rotation=45, bbox=box, **centre)
    elif v == 2:  # Original 'markevery'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.plot([0.2, 0.5, 0.8], [0.5, 0.5, 0.5], marker="o", markevery=1)
        ax.text(0.5, 0.5 if bad else 0.7, "Reading", bbox=box, **centre)
    elif v == 3:
        fig = _fig((4.6, 3.0), 110, layout="constrained")
        ax = fig.subplots()
        ax.plot([1, 2, 3], [3, 5, 4], "D-")
        ax.set(xlim=(0, 4), ylim=(0, 8))
        ax.text(2.0, 5.0 if bad else 7.0, "Sample B", **centre)
    elif v == 4:
        fig = _fig((5.0, 3.2), 100, layout="constrained")
        ax = fig.subplots()
        ax.scatter([1, 2, 3, 4], [2, 6, 4, 7])
        ax.set(xlim=(0, 5), ylim=(0, 9))
        ax.annotate("Target", xy=(3, 4), xytext=(2, 6) if bad else (3.5, 1.8),
                    arrowprops=dict(arrowstyle="->"), bbox=box, **centre)
    elif v == 5:  # holdout
        fig = _fig((5.8, 2.9), 110, layout="constrained")
        a1, a2 = fig.subplots(1, 2)
        a1.scatter([0.3, 0.7], [0.4, 0.6])
        a1.set(xlim=(0, 1), ylim=(0, 1))
        a2.scatter([0.2, 0.5, 0.8], [0.3, 0.5, 0.7])
        a2.set(xlim=(0, 1), ylim=(0, 1))
        a2.text(0.5, 0.5 if bad else 0.85, "Node", bbox=box, **centre)
    elif v == 6:  # holdout
        fig = _fig((4.6, 3.4), 100, layout="constrained")
        ax = fig.subplots()
        ax.scatter([0.2, 0.5, 0.8], [0.7, 0.5, 0.3])
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.text(0.5 if bad else 0.65, 0.5 if bad else 0.78, "Slope", rotation=-35, bbox=box, **centre)
    else:  # v == 7 holdout
        fig = _fig((4.8, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        ax.scatter([1, 2, 3], [1, 2, 1])
        ax.scatter([1, 2, 3], [3, 4, 3])
        ax.set(xlim=(0, 4), ylim=(0, 6))
        ax.text(2.0, 4.0 if bad else 5.3, "Series 2", bbox=box, **centre)
    return fig


def _cat_mark_rim(v: int, bad: bool) -> Figure:
    centre = dict(ha="center", va="center")
    box = dict(facecolor="white", edgecolor="0.7", pad=2)
    if v == 0:  # Original 'mark_rim'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.scatter([0.5], [0.5], s=24**2)
        ax.text(0.5, 0.565 if bad else 0.72, "Reading", bbox=box, **centre)
    elif v == 1:
        fig = _fig((4.4, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.plot([0.5], [0.5], marker="o", ms=24, ls="none")
        ax.text(0.5, 0.42 if bad else 0.22, "Below", bbox=box, **centre)
    elif v == 2:
        fig = _fig((5.0, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.scatter([0.4], [0.5], s=28**2)
        ax.text(0.45 if bad else 0.68, 0.5, "Label", ha="left", va="center", bbox=box)
    elif v == 3:
        fig = _fig((4.5, 3.2), 120, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.scatter([0.22 if bad else 0.60], [0.86 if bad else 0.30], s=26**2, label="Observed")
        ax.legend(loc="upper left", framealpha=1)
    elif v == 4:
        fig = _fig((4.8, 3.4), 100, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 10), ylim=(0, 10))
        ax.scatter([2, 5, 8], [3, 5, 3], s=[36, 30**2, 36])
        ax.text(5.0, 5.75 if bad else 7.8, "Cluster", bbox=box, **centre)
    elif v == 5:  # holdout
        fig = _fig((4.5, 3.5), 110, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.scatter([0.5], [0.5], s=28**2)
        ax.text(0.56 if bad else 0.72, 0.56 if bad else 0.78, "Diag", rotation=45, bbox=box, **centre)
    elif v == 6:  # holdout
        fig = _fig((5.8, 3.0), 100, layout="constrained")
        a1, a2 = fig.subplots(1, 2)
        a1.set(xlim=(0, 1), ylim=(0, 1))
        a2.set(xlim=(0, 1), ylim=(0, 1))
        a2.plot([0.6], [0.5], marker="s", ms=22, ls="none")
        a2.text(0.54 if bad else 0.2, 0.5, "Tag", ha="right", va="center", bbox=box)
    else:  # v == 7 holdout
        fig = _fig((4.2, 3.2), 120, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 100), ylim=(0, 100))
        ax.scatter([50], [50], s=26**2)
        ax.text(50, 42.5 if bad else 20, "Zone", bbox=box, **centre)
    return fig


def _cat_rim_clip(v: int, bad: bool) -> Figure:
    if v == 0:  # Original 'rim_clip'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.scatter([0.985 if bad else 0.9], [0.5], s=24**2)
    elif v == 1:
        fig = _fig((4.4, 3.0), 110, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.scatter([0.015 if bad else 0.14], [0.5], s=24**2)
    elif v == 2:
        fig = _fig((4.2, 3.2), 100, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.plot([0.5], [0.98 if bad else 0.84], marker="o", ms=22, ls="none")
    elif v == 3:
        fig = _fig((4.8, 3.0), 110, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.scatter([0.5], [0.02 if bad else 0.16], s=26**2)
    elif v == 4:
        fig = _fig((5.0, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 10), ylim=(0, 10))
        ax.scatter([3, 6, 9.85 if bad else 8.4], [4, 5, 6], s=[40, 60, 30**2])
    elif v == 5:  # holdout
        fig = _fig((4.8, 4.4), 100, layout="constrained")
        a1, a2 = fig.subplots(2, 1)
        a1.set(xlim=(0, 1), ylim=(0, 1))
        a2.set(xlim=(0, 1), ylim=(0, 1))
        a1.plot([0.015 if bad else 0.14], [0.5], marker="D", ms=20, ls="none")
    elif v == 6:  # holdout
        fig = _fig((4.0, 4.0), 110, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.scatter([0.98 if bad else 0.84], [0.97 if bad else 0.84], s=22**2)
    else:  # v == 7 holdout
        fig = _fig((5.2, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.set(xlim=(0, 100), ylim=(0, 100))
        ax.scatter([20, 50, 80], [30, 98.5 if bad else 82, 40], s=24**2)
    return fig


def _cat_line_overlap(v: int, bad: bool) -> Figure:
    centre = dict(ha="center", va="center")
    box = dict(facecolor="white", edgecolor="0.7", pad=2)
    if v == 0:  # Original 'segment'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.plot([0.2, 0.5, 0.8], [0.5, 0.5, 0.5])
        ax.text(0.5, 0.5 if bad else 0.7, "Reading", bbox=box, **centre)
    elif v == 1:  # Original 'transparent_key'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.plot([0.15, 0.85], [0.42, 0.42], label="Observed")
        ax.legend(loc="center", borderpad=1.5, framealpha=1 if bad else 0)
    elif v == 2:  # Original 'dash_gap'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        third = 0.8 * ax.bbox.width * 72 / fig.dpi / 3
        style = "-" if bad else (0, (third, third))
        ax.plot([0.1, 0.9], [0.5, 0.5], lw=1, ls=style)
        ax.text(0.5, 0.5, "Reading", bbox=box, **centre)
    elif v == 3:
        fig = _fig((4.8, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        ax.plot([0, 10], [0, 10], lw=1.8)
        ax.text(5.0, 5.0 if bad else 8.2, "Linear fit", bbox=box, **centre)
    elif v == 4:
        fig = _fig((5.0, 3.4), 100, layout="constrained")
        ax = fig.subplots()
        ax.plot([0, 1, 2, 3], [0.2, 0.5, 0.5, 0.8], label="Trajectory")
        ax.set(xlim=(0, 3), ylim=(0, 1))
        fig.legend(loc="center" if bad else "outside lower center", framealpha=1 if bad else 0)
    elif v == 5:  # holdout
        fig = _fig((5.4, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        xs = np.linspace(0, 2 * np.pi, 60)
        ax.plot(xs, np.sin(xs))
        ax.set(ylim=(-1.4, 1.5))
        ax.text(np.pi / 2, 1.0 if bad else 1.32, "Maximum", bbox=box, **centre)
    else:  # v == 6 holdout
        fig = _fig((6.0, 2.8), 100, layout="constrained")
        a1, a2 = fig.subplots(1, 2)
        a1.plot([0, 1], [0.2, 0.8])
        a2.plot([0, 1], [0.9, 0.1])
        a2.text(0.5, 0.5 if bad else 0.85, "R² = 0.94", bbox=box, **centre)
    return fig


def _cat_axes_overlap(v: int, bad: bool) -> Figure:
    if v == 0:
        fig = _fig((5.0, 3.0), 100)
        fig.add_axes([0.10, 0.18, 0.48, 0.68])
        fig.add_axes([0.45 if bad else 0.68, 0.18, 0.28, 0.68])
    elif v == 1:
        fig = _fig((4.4, 4.0), 100)
        fig.add_axes([0.16, 0.12, 0.74, 0.48])
        fig.add_axes([0.16, 0.46 if bad else 0.68, 0.74, 0.25])
    elif v == 2:
        fig = _fig((5.2, 2.8), 110)
        fig.subplots(1, 2)
        fig.subplots_adjust(wspace=-0.25 if bad else 0.35)
    elif v == 3:
        fig = _fig((4.4, 4.2), 110)
        fig.subplots(2, 1)
        fig.subplots_adjust(hspace=-0.25 if bad else 0.38)
    elif v == 4:
        fig = _fig((4.8, 3.6), 100)
        fig.add_axes([0.12, 0.42, 0.48, 0.46])
        fig.add_axes([0.46 if bad else 0.66, 0.12, 0.30, 0.44 if bad else 0.30])
    elif v == 5:  # holdout
        fig = _fig((5.8, 4.6), 100)
        fig.subplots(2, 2)
        fig.subplots_adjust(wspace=-0.22 if bad else 0.36, hspace=0.38)
    else:  # v == 6 holdout
        fig = _fig((6.4, 2.6), 100)
        fig.subplots(1, 3)
        fig.subplots_adjust(wspace=-0.20 if bad else 0.40)
    return fig


def _cat_bar_nonzero_baseline(v: int, bad: bool) -> Figure:
    if v == 0:
        fig = _fig((4.4, 3.0), 110, layout="constrained")
        ax = fig.subplots()
        ax.bar(["A", "B", "C"], [82, 88, 94])
        ax.set_ylim(70 if bad else 0, 102)
    elif v == 1:
        fig = _fig((4.8, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.barh(["M1", "M2", "M3"], [65, 74, 83])
        ax.set_xlim(45 if bad else 0, 92)
    elif v == 2:
        fig = _fig((5.0, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        x = np.arange(3)
        ax.bar(x - 0.18, [18, 22, 25], width=0.34, label="G1")
        ax.bar(x + 0.18, [20, 24, 28], width=0.34, label="G2")
        ax.set_xticks(x, ["C1", "C2", "C3"])
        ax.set_ylim(12 if bad else 0, 34)
    elif v == 3:
        fig = _fig((4.4, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.bar(["X", "Y", "Z"], [-25, -35, -42])
        ax.set_ylim(-50, -10 if bad else 0)
    elif v == 4:
        fig = _fig((4.6, 3.0), 110, layout="constrained")
        ax = fig.subplots()
        if bad:
            ax.bar(["P", "Q", "R"], [15, 22, 28], bottom=50)
            ax.set_ylim(48, 86)
        else:
            ax.bar(["P", "Q", "R"], [65, 72, 78], bottom=0)
            ax.set_ylim(0, 86)
    elif v == 5:  # holdout
        fig = _fig((6.0, 2.8), 100, layout="constrained")
        a1, a2 = fig.subplots(1, 2)
        a1.bar(["A", "B"], [40, 60])
        a1.set_ylim(0, 70)
        a2.bar(["A", "B"], [88, 95])
        a2.set_ylim(80 if bad else 0, 102)
    elif v == 6:  # holdout
        fig = _fig((4.2, 3.0), 120, layout="constrained")
        ax = fig.subplots()
        ax.bar(["S1", "S2", "S3"], [991, 995, 998])
        ax.set_ylim(985 if bad else 0, 1050)
    else:  # v == 7 holdout
        fig = _fig((5.2, 3.2), 100, layout="constrained")
        ax = fig.subplots()
        y = np.arange(3)
        ax.barh(y - 0.18, [3.6, 4.1, 4.5], height=0.34)
        ax.barh(y + 0.18, [3.9, 4.3, 4.8], height=0.34)
        ax.set_yticks(y, ["D1", "D2", "D3"])
        ax.set_xlim(2.5 if bad else 0, 5.5)
    return fig


def _cat_long_label_overflow(v: int, bad: bool) -> Figure:
    if v == 0:
        fig = _fig((3.6, 2.8), 110, layout=None if bad else "constrained")
        ax = fig.subplots()
        ax.set_yticks([0, 1], ["Very long experimental site identifier" if bad else "Site A", "Site B"])
    elif v == 1:
        fig = _fig((3.2, 2.6), 110)
        fig.subplots()
        fig.suptitle(
            "Comprehensive Longitudinal Multi-Site Experimental Evaluation Across All Seasons" if bad
            else "Multi-site evaluation",
            y=0.96,
        )
    elif v == 2:
        fig = _fig((4.0, 2.8), 100, layout=None if bad else "constrained")
        ax = fig.subplots()
        ax.plot([0, 1], [0, 1], label="Extraordinary long model configuration descriptor" if bad else "Model A")
        ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5))
    elif v == 3:
        fig = _fig((4.0, 2.4), 110, layout=None if bad else "constrained")
        ax = fig.subplots()
        ax.set_xlabel("Measurement time\n(elapsed hours)\n[UTC]" if bad else "Elapsed time (h)",
                      labelpad=18 if bad else 4)
    elif v == 4:
        fig = _fig((3.6, 2.8), 100, layout=None if bad else "constrained")
        ax = fig.subplots()
        im = ax.imshow(np.arange(9).reshape(3, 3))
        bar = fig.colorbar(im, ax=ax)
        bar.set_label("Normalized intensity\n(arbitrary units)" if bad else "Intensity",
                      labelpad=24 if bad else 4)
    elif v == 5:  # holdout
        fig = _fig((4.4, 2.5), 110, layout=None if bad else "constrained")
        a1, a2 = fig.subplots(1, 2)
        a2.set_title("Extremely verbose right-panel title overflowing margin" if bad else "Panel b", loc="left")
    else:  # v == 6 holdout
        fig = _fig((4.0, 2.4), 110, layout=None if bad else "constrained")
        ax = fig.subplots()
        ax.set_xticks([0, 1, 2], ["Category alpha long", "Category beta long", "Category gamma long"])
        for lbl in ax.get_xticklabels():
            lbl.set_rotation(60 if bad else 25)
            lbl.set_ha("right")
    return fig


def _cat_legend_occlusion(v: int, bad: bool) -> Figure:
    if v == 0:  # Original 'scatter_legend'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.scatter([0.2, 0.5, 0.8], [0.3, 0.5, 0.3], label="Observed")
        ax.legend(loc="center" if bad else "upper center", framealpha=1)
    elif v == 1:  # Original 'line_legend'
        fig = _fig((4, 3), 120)
        ax = fig.subplots()
        ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, 0.5, 1], yticks=[0, 0.5, 1])
        ax.plot([0.2, 0.5, 0.8], [0.3, 0.5, 0.3], "o-", label="Observed")
        ax.legend(loc="center" if bad else "upper center", framealpha=1)
    elif v == 2:
        fig = _fig((4.8, 3.2), 100, layout="constrained")
        ax = fig.subplots()
        ax.scatter([0.3, 0.5, 0.7], [0.45, 0.5, 0.55], label="Cohort A")
        ax.set(xlim=(0, 1), ylim=(0, 1))
        fig.legend(loc="center" if bad else "outside lower center", framealpha=1 if bad else 0)
    elif v == 3:
        fig = _fig((5.0, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        ax.plot([0.1, 0.2, 0.4, 0.8], [0.85, 0.88, 0.6, 0.2], "o-", label="Sensor 1")
        ax.plot([0.1, 0.2, 0.4, 0.8], [0.75, 0.72, 0.5, 0.15], "s--", label="Sensor 2")
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.legend(loc="upper left" if bad else "upper right", framealpha=1)
    elif v == 4:
        fig = _fig((4.6, 3.0), 100, layout="constrained")
        ax = fig.subplots()
        ax.plot([0, 1], [0.1, 0.9], label="Method A")
        ax.plot([0, 1], [0.9, 0.1], label="Method B")
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.legend(loc="center" if bad else "upper center", framealpha=1)
    elif v == 5:  # holdout
        fig = _fig((5.8, 2.8), 100, layout="constrained")
        a1, a2 = fig.subplots(1, 2)
        a1.scatter([0.75, 0.82, 0.88], [0.80, 0.85, 0.78], label="Cluster")
        a1.set(xlim=(0, 1), ylim=(0, 1))
        a1.legend(loc="upper right" if bad else "lower left", framealpha=1)
        a2.plot([0, 1], [0.2, 0.7])
    else:  # v == 6 holdout
        fig = _fig((4.8, 3.2), 110, layout="constrained")
        ax = fig.subplots()
        ax.set_yscale("log")
        ax.scatter([1, 2, 3, 4], [10, 4, 1.2, 0.16], label="Decay")
        ax.set(xlim=(0.5, 4.5), ylim=(0.1, 30))
        ax.legend(loc="lower right" if bad else "upper right", framealpha=1)
    return fig


def _cat_word_downsampling(v: int, bad: bool, pdf_path: Path):
    if v == 0:
        # 96.2 ppi (Word semi-transparent SVG rasterization) vs pure vector PDF
        _make_pdf_with_raster(pdf_path, width_pt=288, height_pt=216,
                              img_w=289, img_h=192, draw_w_pt=216, draw_h_pt=144,
                              vector_only=not bad)
    elif v == 1:
        # 200 ppi (Word PNG downsampling) vs 300 ppi clean
        px = 400 if bad else 600
        _make_pdf_with_raster(pdf_path, width_pt=288, height_pt=216,
                              img_w=px, img_h=px // 2, draw_w_pt=144, draw_h_pt=72)
    elif v == 2:
        # 94 ppi vs 320 ppi
        px = 188 if bad else 640
        _make_pdf_with_raster(pdf_path, width_pt=216, height_pt=216,
                              img_w=px, img_h=px, draw_w_pt=144, draw_h_pt=144)
    elif v == 3:
        # 196 ppi in Form XObject vs 350 ppi in Form XObject
        px = 196 if bad else 350
        _make_pdf_with_raster(pdf_path, width_pt=216, height_pt=144,
                              img_w=px, img_h=px, draw_w_pt=72, draw_h_pt=72, use_form=True)
    elif v == 4:
        # 98.5 ppi on rotated page vs 300 ppi on rotated page
        px = 197 if bad else 600
        _make_pdf_with_raster(pdf_path, width_pt=216, height_pt=288,
                              img_w=px, img_h=px, draw_w_pt=144, draw_h_pt=144, rotate=90)
    elif v == 5:  # holdout
        # 2-page PDF with 204 ppi on page 2 vs 310 ppi on both pages
        px = 408 if bad else 620
        _make_pdf_with_raster(pdf_path, width_pt=288, height_pt=216,
                              img_w=px, img_h=px // 2, draw_w_pt=144, draw_h_pt=72, pages=2)
    else:  # v == 6 holdout
        # Hybrid Matplotlib PDF with 96 ppi embedded image vs 360 ppi
        fig = _fig((3.0, 2.0), 100)
        ax = fig.add_axes([0.1, 0.1, 0.5, 0.5])
        ax.set_axis_off()
        size = (144, 96) if bad else (540, 360)
        ax.imshow(np.zeros((*size[::-1], 3), dtype=np.uint8), interpolation="none")
        fig.text(0.1, 0.82, "Figure 1", fontsize=10)
        with mpl.rc_context({"pdf.fonttype": 42}):
            fig.savefig(pdf_path, format="pdf")


# 16 categories: 5 dev each = 80 dev pairs; 8 cats with 3 holdout + 8 cats with 2 holdout = 40 holdout pairs.
CATEGORY_SPECS = [
    ("text_overlap", _cat_text_overlap, 5, 3, "figure"),
    ("text_clipped", _cat_text_clipped, 5, 3, "figure"),
    ("low_contrast", _cat_low_contrast, 5, 3, "figure"),
    ("empty_colorbar", _cat_empty_colorbar, 5, 2, "figure"),
    ("missing_colorbar", _cat_missing_colorbar, 5, 2, "figure"),
    ("log_domain", _cat_log_domain, 5, 2, "figure"),
    ("mark_outside", _cat_mark_outside, 5, 3, "figure"),
    ("mark_overlap", _cat_mark_overlap, 5, 3, "figure"),
    ("mark_rim", _cat_mark_rim, 5, 3, "figure"),
    ("rim_clip", _cat_rim_clip, 5, 3, "figure"),
    ("line_overlap", _cat_line_overlap, 5, 2, "figure"),
    ("axes_overlap", _cat_axes_overlap, 5, 2, "figure"),
    ("bar_nonzero_baseline", _cat_bar_nonzero_baseline, 5, 3, "figure"),
    ("long_label_overflow", _cat_long_label_overflow, 5, 2, "figure"),
    ("legend_occlusion", _cat_legend_occlusion, 5, 2, "figure"),
    ("word_downsampling", _cat_word_downsampling, 5, 2, "pdf"),
]


def _summarize(rows):
    counts = dict(TP=0, FP=0, FN=0, TN=0)
    total_ms = 0.0
    for r in rows:
        counts[r["outcome"]] += 1
        total_ms += r["ms"]
    tp, fp, fn, tn = counts["TP"], counts["FP"], counts["FN"], counts["TN"]
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    return dict(
        **counts,
        figures=len(rows),
        pairs=len(rows) // 2,
        recall=round(recall, 4),
        fpr=round(fpr, 4),
        precision=round(precision, 4),
        mean_ms_per_figure=round(total_ms / len(rows), 3) if rows else 0.0,
    )


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    pdf_dir = out / "pdfs"
    pdf_dir.mkdir(exist_ok=True)
    rows = []
    for cat, builder, n_dev, n_holdout, mode in CATEGORY_SPECS:
        for v in range(n_dev + n_holdout):
            split = "dev" if v < n_dev else "holdout"
            pair_id = f"{cat}_{split}_{v:02d}"
            for bad in (True, False):
                label = "bad" if bad else "control"
                if mode == "figure":
                    fig = builder(v, bad)
                    t0 = perf_counter()
                    issues = audit_figure(fig)
                    ms = (perf_counter() - t0) * 1000.0
                else:
                    pdf_path = pdf_dir / f"{pair_id}-{label}.pdf"
                    builder(v, bad, pdf_path)
                    t0 = perf_counter()
                    report = inspect_file(pdf_path)
                    ms = (perf_counter() - t0) * 1000.0
                    issues = report["issues"]
                positive = any(i["severity"] in ("error", "warning") for i in issues)
                outcome = ("T" if positive == bad else "F") + ("P" if positive else "N")
                rows.append(dict(
                    pair_id=pair_id,
                    category=cat,
                    split=split,
                    mode=mode,
                    bad=bad,
                    outcome=outcome,
                    ms=round(ms, 3),
                    codes=sorted({i["code"] for i in issues if i["severity"] in ("error", "warning")}),
                    issues=issues,
                ))

    dev_rows = [r for r in rows if r["split"] == "dev"]
    holdout_rows = [r for r in rows if r["split"] == "holdout"]
    by_category = {}
    for cat, *_ in CATEGORY_SPECS:
        cat_rows = [r for r in rows if r["category"] == cat]
        by_category[cat] = dict(
            dev=_summarize([r for r in cat_rows if r["split"] == "dev"]),
            holdout=_summarize([r for r in cat_rows if r["split"] == "holdout"]),
            overall=_summarize(cat_rows),
        )
    overall = _summarize(rows)
    return dict(
        counts={k: overall[k] for k in ("TP", "FP", "FN", "TN")},
        dev=_summarize(dev_rows),
        holdout=_summarize(holdout_rows),
        overall=overall,
        by_category=by_category,
        probes=rows,
    )


def validate(folder: Path, source: Path):
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    data_hash = digest(source)
    files = manifest["files"]
    required = {"figure.pdf", "figure.png", "figure.svg", "outlined.svg", "thumb.png"}
    if source.parent == folder:
        required.add("data.csv")
    if not required <= files.keys() or data_hash != manifest["input_sha256"]:
        raise ValueError("Incomplete manifest or mismatched input SHA-256")
    for filename, expected in files.items():
        if digest(folder / filename) != expected:
            raise ValueError(f"SHA-256 mismatch for {filename}")
    return dict(input_sha256=data_hash, checked_files=len(files), issues=manifest["issues"])


def rebuild(out: Path):
    results = {}
    combined = hashlib.sha256()
    for case in CASES:
        row = results[case] = {}
        folder = out / case
        try:
            start = perf_counter()
            try:
                gallery(case, out=out, seed=42, dpi=300)
            finally:
                row["seconds"] = perf_counter() - start
            row.update(validate(folder, folder / "data.csv"))
            combined.update((folder / "data.csv").read_bytes())
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
    complete = all("error" not in row for row in results.values())
    return dict(seed=42, dpi=300, seconds=sum(row["seconds"] for row in results.values()),
                concatenated_csv_sha256=combined.hexdigest() if complete else None, cases=results)


def chinese(out: Path, font: str):
    source = out / "input.csv"
    source.write_text("时间,温度,组别\n1,20,对照\n2,21,对照\n1,22,实验\n2,24,实验\n",
                      encoding="utf-8", newline="\n")
    folder = out / "chinese"
    plot(source, x="时间", y="温度", group="组别", font=font, out=folder)
    result = validate(folder, source)
    pdf = folder / "figure.pdf"
    fonts = inspect_file(pdf)["fonts"]
    pdf_text = PdfReader(pdf).pages[0].extract_text()
    svg = ElementTree.parse(folder / "figure.svg")
    svg_text = "\n".join("".join(node.itertext()) for node in svg.findall(".//{*}text"))
    labels = ("时间", "温度", "对照", "实验")
    if not fonts or not all(f["embedded"] for f in fonts):
        raise ValueError("Cannot confirm embedded PDF fonts")
    if not all(label in pdf_text and label in svg_text for label in labels):
        raise ValueError("Missing Chinese text in PDF or SVG")
    return dict(font=font, pdf_fonts=fonts, verified_labels=labels, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New output directory")
    parser.add_argument("--font", help="Installed family for an optional Chinese CSV test")
    args = parser.parse_args()
    try:
        args.out.mkdir(parents=True)
    except FileExistsError:
        parser.error("Choose a new directory for --out")
    packages = ("scifig-workflow", "matplotlib", "numpy", "Pillow", "pypdf")
    report = dict(python=platform.python_version(), system=platform.system(),
                  versions={key: version(key) for key in packages})
    with mpl.rc_context({k: v for k, v in mpl.rcParamsDefault.items() if k != "backend"}):
        report.update(measure(args.out / "probes"))
        report["gallery"] = rebuild(args.out / "gallery")
        if args.font:
            try:
                report["chinese"] = chinese(args.out, args.font)
            except Exception as exc:
                report["chinese"] = dict(font=args.font, error=f"{type(exc).__name__}: {exc}")
    path = args.out / "report.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")
    cases = report["gallery"]["cases"]
    failed = [key for key, row in cases.items() if "error" in row]
    dev, hold = report["dev"], report["holdout"]
    print(
        f"DEV ({dev['pairs']} pairs): TP={dev['TP']} FP={dev['FP']} FN={dev['FN']} TN={dev['TN']} "
        f"recall={dev['recall']:.4f} fpr={dev['fpr']:.4f} mean={dev['mean_ms_per_figure']:.2f}ms/fig"
    )
    print(
        f"HOLDOUT ({hold['pairs']} pairs): TP={hold['TP']} FP={hold['FP']} FN={hold['FN']} TN={hold['TN']} "
        f"recall={hold['recall']:.4f} fpr={hold['fpr']:.4f} mean={hold['mean_ms_per_figure']:.2f}ms/fig"
    )
    print(
        f"OVERALL ({report['overall']['pairs']} pairs): {report['counts']} "
        f"Gallery {len(cases) - len(failed)}/{len(cases)} {report['gallery']['seconds']:.3f} s {path}"
    )
    if failed or "error" in report.get("chinese", {}):
        raise SystemExit("Build or verification failed. See report.json for details.")


if __name__ == "__main__":
    main()
