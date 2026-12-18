"""Figures from measured RTL frame counters and post-synthesis STA."""
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[1]/"build/mpl"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import numpy as np

from systems import BANDWIDTHS


def plot(cores, systems, dest):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "text.color": "#142e42", "axes.labelcolor": "#142e42",
                         "xtick.color": "#314d62", "ytick.color": "#314d62"})
    colors = ["#3568a8", "#3568a8", "#145379", "#cc6525", "#cc6525", "#007c70"]
    ids = [row["id"] for row in cores]
    by_key = {(r["id"], r["memory"], r["bits_per_cycle"]): r for r in systems}
    cmap = LinearSegmentedColormap.from_list("rate", ["#eff5fa","#a8dbd9","#17867d","#103959"])
    fig, axes = plt.subplots(1, 3, figsize=(12, 5.6))
    fig.subplots_adjust(wspace=.13, top=.72, bottom=.14, left=.085, right=.97)
    fig.text(.04,.915,"Throughput by input bandwidth", fontsize=19, weight="bold")
    fig.text(.04,.85,"Measured output pixels per cycle   /   900 outputs per frame, including fill and drain")
    for mode, (ax, name) in enumerate(zip(axes, ["M0   Reload", "M1   Sliding window", "M2   Line buffer"])):
        a = np.array([[by_key[i, f"M{mode}", b]["effective_px_cycle"] for b in BANDWIDTHS] for i in ids])
        ax.imshow(a, vmin=0, vmax=2, cmap=cmap, aspect="auto")
        ax.set_title(name, pad=12, loc="left", weight="bold", color="#142e42")
        ax.set_xticks(range(3), BANDWIDTHS)
        ax.set_yticks(range(len(ids)), ids if mode == 0 else [])
        ax.tick_params(length=0, pad=7)
        ax.spines[:].set_visible(False)
        for (i,j),v in np.ndenumerate(a):
            ax.text(j,i,f"{v:.3f}",ha="center",va="center",color="white" if v>1.15 else "#102e45")
    fig.text(.52,.025,"External input limit (bits / cycle)",ha="center")
    fig.savefig(dest/"bandwidth.png",dpi=170)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12,5.8), sharey=True)
    fig.subplots_adjust(wspace=.12, top=.72, bottom=.16, left=.085, right=.97)
    fig.text(.04,.915,"Area and estimated output rate", fontsize=19, weight="bold")
    fig.text(.04,.85,"Each point uses its own estimated Fmax   /   SKY130 HD, TT, 1.8 V, 25 °C")
    panels = [cores, [by_key[i,"M1",24] for i in ids]]
    for ax, rows, title in zip(axes, panels, ["Core with ideal input", "System with M1 at 24 bits / cycle"]):
        ax.set_title(title, loc="left", weight="bold", color="#142e42", pad=12)
        ax.grid(axis="y", color="#dce5eb")
        ax.set_axisbelow(True)
        ax.set_xlim(9,67)
        ax.set_ylim(0,260)
        ax.set_xlabel("Cell area (thousand µm²)")
        for r, color in zip(rows, colors):
            if r["estimated_mpx_s"] == "":
                continue
            x, y = r["area_um2"]/1000, r["estimated_mpx_s"]
            ax.scatter(x,y,color=color,s=70)
            offset = {"S2": (-6, -15), "P3": (18, 9), "P1": (0, 8)}.get(r["id"], (0, 9))
            ax.annotate(f"{r['id']}  {y:.1f}", (x,y), xytext=offset, textcoords="offset points",
                        ha="center", fontsize=10, color=color, weight="bold")
    axes[0].set_ylabel("Estimated Moutputs / s")
    fig.savefig(dest/"area_rate.png",dpi=170)
    plt.close(fig)
