"""Figures for results/metrics, styled like plot_results.py."""
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[1]/"build/mpl"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from systems import BANDWIDTHS

INK, SUB, GRID = "#142e42", "#314d62", "#dce5eb"
MEM = {"M0": "#257de0", "M1": "#f47230", "M2": "#00b894"}   # validated categorical slots 1-3
MEM_NAME = {"M0": "M0 reload", "M1": "M1 sliding window", "M2": "M2 line buffer"}
MARK = {"M0": "o", "M1": "s", "M2": "D"}


def style():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "text.color": INK, "axes.labelcolor": INK,
                         "xtick.color": SUB, "ytick.color": SUB})


def header(fig, title, note):
    fig.text(.04, .915, title, fontsize=19, weight="bold")
    fig.text(.04, .85, note, color=SUB)


def legend(fig, keys):
    handles = [plt.Line2D([], [], marker=MARK[k], ls="", color=MEM[k], markersize=8,
                          markeredgecolor="white", label=MEM_NAME[k]) for k in keys]
    fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(.97, .93), frameon=False,
               ncol=3, fontsize=10)


def roofline(systems, dest):
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.8), sharey=True)
    fig.subplots_adjust(wspace=.1, top=.72, bottom=.14, left=.07, right=.97)
    header(fig, "Roofline: input limit vs multipliers",
           "Measured MAC / cycle over the whole frame   /   grey: port ceiling and 1, 3, 9, 18 multipliers   /   dotted: M2 feeder, 1 px / cycle")
    x = np.logspace(np.log10(.7), np.log10(15), 50)
    for ax, bits in zip(axes, BANDWIDTHS):
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(.7, 15)
        ax.set_ylim(.5, 40)
        ax.plot(x, bits/8*x, color="#8aa1b1", lw=2)
        lx = min(14, 30/(bits/8))
        ax.text(lx/1.6, bits/8*lx/1.6*1.35, f"port {bits} b", color=SUB, fontsize=9, ha="right")
        for m in (1, 3, 9, 18):
            ax.axhline(m, color=GRID, lw=1.2, zorder=0)
            ax.text(14.5, m*1.08, f"{m} mult", ha="right", fontsize=8.5, color=SUB)
        if bits > 8:
            ax.plot([7.9102], [7.9102], alpha=0)
            ax.hlines(7.9102, 5, 8.3, color=MEM["M2"], lw=1.3, ls=":")
        ax.set_title(f"{bits} bits / cycle", loc="left", weight="bold", pad=12)
        ax.set_xlabel("Arithmetic intensity (MAC / input byte)")
        ax.set_xticks([1, 3, 9], ["1", "3", "9"])
        rows = [r for r in systems if r["bits_per_cycle"] == bits]
        groups = {}
        for r in rows:
            key = (r["memory"], round(r["measured_mac_cycle"], 0))
            groups.setdefault(key, []).append(r)
        for (mem, _), grp in groups.items():
            r = grp[0]
            ax.scatter(r["mac_per_byte"], r["measured_mac_cycle"], s=70, color=MEM[mem],
                       marker=MARK[mem], edgecolor="white", linewidth=1.5, zorder=3)
            above = len(grp) > 3 and mem == "M0"
            ax.annotate("/".join(g["id"] for g in grp), (r["mac_per_byte"], r["measured_mac_cycle"]),
                        xytext=(-4, 9) if above else (7, -3), textcoords="offset points",
                        fontsize=8.5, color=INK, ha="left")
    axes[0].set_ylabel("MAC / cycle")
    axes[0].set_yticks([1, 3, 9, 18], ["1", "3", "9", "18"])
    legend(fig, MEM)
    fig.savefig(dest/"roofline.png", dpi=170)
    plt.close(fig)


def energy(cores, systems, dest):
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.8), gridspec_kw={"width_ratios": [1, 1.5]})
    fig.subplots_adjust(wspace=.22, top=.72, bottom=.14, left=.07, right=.97)
    header(fig, "Energy per output pixel",
           "Gate-level VCD activity + OpenSTA, SKY130 HD TT, 50 MHz, random image   /   zero-delay, no glitches or clock tree")
    ax = axes[0]
    ids = [r["id"] for r in cores]
    y = np.arange(len(ids))
    vals = [r["pj_per_output"] for r in cores]
    ax.barh(y, vals, height=.55, color="#145379")
    for i, v in enumerate(vals):
        ax.text(v + max(vals)*.02, i, f"{v:.1f}", va="center", fontsize=10)
    ax.set_yticks(y, ids)
    ax.invert_yaxis()
    ax.set_xlim(0, max(vals)*1.2)
    ax.set_xlabel("pJ / output")
    ax.set_title("Core with ideal input", loc="left", weight="bold", pad=12)
    ax.grid(axis="x", color=GRID)
    ax.set_axisbelow(True)

    ax = axes[1]
    rows = [r for r in systems if r["bits_per_cycle"] == 24]
    w = .26
    for k, mem in enumerate(MEM):
        vals = [next(r for r in rows if r["id"] == i and r["memory"] == mem)["pj_per_output"] for i in ids]
        ax.bar(np.arange(len(ids)) + (k-1)*w, vals, width=w-.03, color=MEM[mem], label=MEM_NAME[mem])
    ax.set_xticks(np.arange(len(ids)), ids)
    ax.set_ylabel("pJ / output")
    ax.set_title("System at 24 bits / cycle", loc="left", weight="bold", pad=12)
    ax.grid(axis="y", color=GRID)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=10, loc="upper right")
    fig.savefig(dest/"energy.png", dpi=170)
    plt.close(fig)


def traffic(systems, scale, dest):
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.8))
    fig.subplots_adjust(wspace=.25, top=.72, bottom=.14, left=.07, right=.97)
    header(fig, "Input traffic and on-chip storage",
           "Left: measured, 32×32 frame   /   Right: model checked against the measured reads at width 32, 3×3 kernel")
    ax = axes[0]
    for mem in MEM:
        pts = [r for r in systems if r["bits_per_cycle"] == 24 and r["memory"] == mem
               and r["id"] in ("P9", "U2")]
        for r in pts:
            ax.scatter(r["front_storage_bits"], r["reads_vs_lower_bound"], s=80, color=MEM[mem],
                       marker=MARK[mem], edgecolor="white", linewidth=1.5, zorder=3)
        bits = " / ".join(f"{r['id']} {r['front_storage_bits']} b" for r in pts)
        ax.annotate(f"{mem}  {pts[0]['reads_vs_lower_bound']:.2f}×   ({bits})",
                    (pts[0]["front_storage_bits"], pts[0]["reads_vs_lower_bound"]),
                    xytext=(-4, 12), textcoords="offset points", fontsize=9.5,
                    ha="right" if mem == "M2" else "left")
    ax.axhline(1, color="#8aa1b1", lw=1.5, ls="--")
    ax.text(45, .55, "lower bound: each pixel read once", color=SUB, fontsize=9)
    ax.set_xscale("log")
    ax.set_xlim(40, 2000)
    ax.set_ylim(0, 9)
    ax.set_xlabel("Feeder flip-flops (bits)")
    ax.set_ylabel("Pixels read ÷ 1024")
    ax.set_title("Reads vs storage, measured", loc="left", weight="bold", pad=12)
    ax.grid(axis="y", color=GRID)
    ax.set_axisbelow(True)

    ax = axes[1]
    for mem in MEM:
        pts = [r for r in scale if r["kernel"] == 3 and r["memory"] == mem]
        ax.plot([r["width"] for r in pts], [r["storage_bits"] for r in pts], color=MEM[mem],
                lw=5 if mem == "M0" else 2, marker=MARK[mem], markersize=9 if mem == "M0" else 6,
                label=f"{MEM_NAME[mem]}: {pts[0]['reads_per_output']:.2f} → "
                f"{pts[-1]['reads_per_output']:.2f} reads / output", zorder=2 if mem == "M0" else 3)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ax.set_xticks([32, 64, 128, 256, 512, 1024], ["32", "64", "128", "256", "512", "1024"])
    ax.set_xlabel("Image width W")
    ax.set_ylabel("Window storage (bits)")
    ax.text(32, 95, "M0 and M1 both keep one 3×3 window, 72 bits", color=SUB, fontsize=9)
    ax.set_title("Storage needed as the image grows", loc="left", weight="bold", pad=12)
    ax.grid(axis="y", color=GRID)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.savefig(dest/"traffic_storage.png", dpi=170)
    plt.close(fig)


def plot(cores, systems, scale, dest):
    style()
    roofline(systems, dest)
    energy(cores, systems, dest)
    traffic(systems, scale, dest)
