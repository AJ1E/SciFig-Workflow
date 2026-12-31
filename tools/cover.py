"""Build web artwork from the frozen tables. No external artwork or fonts."""
from pathlib import Path
import csv

import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import MaxNLocator
from matplotlib import rc_context
from PIL import Image

root = Path(__file__).resolve().parents[1]
INK, TEAL, AMBER, BLUE = "#142f42", "#007568", "#bc4e24", "#21578a"
PAPER, GRID = "#fafaf7", "#d8e0df"


def data(case):
    with (root / "gallery" / case / "data.csv").open(encoding="utf-8") as csvfile:
        return list(csv.DictReader(csvfile))


def axes(fig, bounds, title, sub):
    ax = fig.add_axes(bounds, facecolor=PAPER)
    ax.text(0, 1.26, title, transform=ax.transAxes, weight="bold", fontsize=14)
    ax.text(0, 1.09, sub, transform=ax.transAxes, color="#425664", fontsize=10)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=5, labelsize=9, colors=INK)
    ax.grid(axis="y", color=GRID, lw=.7)
    ax.set_axisbelow(True)
    return ax


def chart(fig, kind, bounds):
    rows = data(kind)
    if kind == "paired":
        ax = axes(fig, bounds, "Paired responses", "Reaction time (ms)   /   n = 12")
        for row in rows:
            a,b = float(row["before_ms"]),float(row["after_ms"])
            ax.plot([0,1],[a,b],color=TEAL if a>b else AMBER, lw=1.45,
                    marker="o" if a>b else "^", ms=4.8, mec=PAPER, mew=.5)
        ax.set(xticks=[0,1], xticklabels=["Before","After"], xlim=(-.09,1.09), yticks=[250,300,350,400])
    elif kind == "band":
        ax = axes(fig, bounds, "Learning curves", "Accuracy (%)   /   mean ± 1 SD")
        matrix = np.array([float(r["accuracy_pct"]) for r in rows]).reshape(8,51)
        x = np.arange(matrix.shape[1])
        center,sd=matrix.mean(0),matrix.std(0,ddof=1)
        ax.fill_between(x,center-sd,center+sd,color="#a9cce1")
        ax.plot(x,matrix.T,color="#3f7b98",lw=.5,alpha=.55)
        ax.plot(x,center,color=BLUE,lw=2.3)
        ax.set(xlim=(0,50), ylim=(45,100), yticks=[50,65,80,95], xticks=[0,10,20,30,40,50],
               xlabel="Epoch")
    elif kind == "heatmaps":
        ax = axes(fig, bounds, "Seasonal patterns", "Inlet temperature anomaly (°C)")
        xs=list(dict.fromkeys(r["month"] for r in rows))
        ys=sorted(set(float(r["depth_m"]) for r in rows))
        table={(float(r["depth_m"]), r["month"]):float(r["anomaly_C"]) for r in rows if r["site"]=="Inlet"}
        matrix=np.array([[table[y,x] for x in xs] for y in ys])
        cmap=LinearSegmentedColormap.from_list("anomaly",[BLUE,"#80bbd9","#f9f5eb","#f1a36d","#9d341b"])
        ax.grid(False)
        mesh=ax.pcolormesh(matrix,cmap=cmap,vmin=-3,vmax=3,edgecolors=PAPER,lw=.65)
        ax.invert_yaxis()
        ax.set(yticks=np.arange(len(ys))+.5,yticklabels=[f"{y:g} m" for y in ys],
               xticks=[.5,3.5,6.5,9.5],xticklabels=["Jan","Apr","Jul","Oct"])
        x,y,w,h=bounds
        cax=fig.add_axes((x,y-.17*h,w,.042*h))
        bar=fig.colorbar(mesh,cax=cax,orientation="horizontal",ticks=[-3,0,3])
        bar.outline.set_visible(False)
        bar.ax.tick_params(length=0,labelsize=8,pad=1.5)


def render(directory):
    directory=Path(directory)
    directory.mkdir(exist_ok=True,parents=True)
    for key in ("paired", "intervals"):
        with Image.open(root / "gallery" / key / "baseline.png") as im:
            im.thumbnail((640, 420), Image.Resampling.LANCZOS)
            im.convert("RGB").save(directory / f"{key}-before.png")
    with rc_context({"font.family":"DejaVu Sans","text.color":INK,"axes.labelcolor":INK,"font.size":9}):
        for social in (False,True):
            fig=Figure(figsize=(12.8,6.4 if social else 4.35),facecolor=PAPER)
            FigureCanvasAgg(fig)
            if social:
                fig.text(.055,.79,"SciFig Workflow",weight="bold",fontsize=37)
                fig.text(.057,.708,"Reproducible figures from your data",fontsize=17,color=TEAL)
            for x,key in zip((.059,.379,.711),("paired","band","heatmaps")):
                chart(fig,key,(x,.155 if social else .21,.239,.386 if social else .542))
            out=directory/("social.png" if social else "cover.png")
            fig.savefig(out,dpi=100 if social else 150)
            with Image.open(out) as im:
                rgb=im.convert("RGB")
            rgb.save(out,optimize=True)


if __name__ == "__main__":
    render(root / "assets")
