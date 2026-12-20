"""Static PNG charts (matplotlib)."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

from .bonds import Bond
from .curve import ALL_TENORS, YieldCurve
from .scenarios import shift_profile

# Validated categorical slots (light surface), in fixed order.
S1, S2, S3, S4 = "#257de0", "#f47230", "#00b894", "#f2a600"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
DIVERGING = LinearSegmentedColormap.from_list("bluered", ["#ec4647", "#efefef", "#257de0"])

plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white",
    "axes.edgecolor": GRID, "axes.labelcolor": TEXT2, "axes.titlecolor": TEXT,
    "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.spines.top": False, "axes.spines.right": False,
    "lines.linewidth": 2, "font.size": 10, "legend.frameon": False,
})

GRID_T = np.linspace(1 / 12, 30, 600)


def _tenor_axis(ax):
    ax.set_xscale("function", functions=(np.sqrt, np.square))
    ticks = [0.25, 1, 2, 3, 5, 7, 10, 20, 30]
    ax.set_xticks(ticks, [f"{t:g}Y" if t >= 1 else "3M" for t in ticks])
    ax.set_xlim(0, 30.5)
    ax.set_xlabel("Term to maturity")


def curve_chart(curve: YieldCurve, path: Path):
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(GRID_T, curve.par_yield(GRID_T) * 100, color=S1, label="Par yield (semi-annual)")
    ax.plot(GRID_T, curve.zero(GRID_T) * 100, color=S2, label="Zero rate (cont. comp.)")
    ax.plot(GRID_T, curve.forward(GRID_T) * 100, color=S3, label="Instantaneous forward")
    tq = [ALL_TENORS[k] for k in curve.quotes]
    ax.scatter(tq, list(curve.quotes.values()), s=40, color=TEXT, zorder=5,
               edgecolor="white", linewidth=2, label="Bank of Canada quote")
    _tenor_axis(ax)
    ax.set_ylabel("Yield (%)")
    ax.set_title(f"Government of Canada yield curve, {pd.Timestamp(curve.date):%d %b %Y}")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def history_curves_chart(curves: dict[str, YieldCurve], path: Path):
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for (label, c), col in zip(curves.items(), [S1, S2, S3, S4]):
        ax.plot(GRID_T, c.par_yield(GRID_T) * 100, color=col,
                label=f"{label} ({pd.Timestamp(c.date):%d %b %Y})")
        ax.scatter([ALL_TENORS[k] for k in c.quotes], list(c.quotes.values()), s=30,
                   color=col, edgecolor="white", linewidth=2, zorder=5)
    _tenor_axis(ax)
    ax.set_ylabel("Par yield (%)")
    ax.set_title("How the curve has moved")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def spreads_chart(yields: pd.DataFrame, path: Path):
    fig, ax = plt.subplots(figsize=(10, 4.5))
    s1 = (yields["10Y"] - yields["2Y"]) * 100
    s2 = (yields["30Y"] - yields["2Y"]) * 100
    ax.plot(s1.index, s1, color=S1, label="2s10s")
    ax.plot(s2.index, s2, color=S2, label="2s30s")
    ax.axhline(0, color=TEXT2, linewidth=1)
    for s, col, name in [(s1, S1, "2s10s"), (s2, S2, "2s30s")]:
        ax.annotate(f"{name}  {s.iloc[-1]:.0f}bp", (s.index[-1], s.iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", color=TEXT, fontsize=9)
    ax.set_ylabel("Spread (bp)")
    ax.set_title("Curve slope: negative = inverted")
    ax.legend(loc="upper left")
    ax.margins(x=0.08)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def price_yield_chart(curve: YieldCurve, bonds: list[Bond], path: Path):
    """Full repricing under parallel shifts vs. the duration and duration+convexity estimates."""
    shifts = np.linspace(-300, 300, 61)
    fig, axes = plt.subplots(1, len(bonds), figsize=(4 * len(bonds), 4.2), sharey=False)
    for ax, b in zip(np.atleast_1d(axes), bonds):
        p0 = b.price(curve)
        y0 = b.ytm(p0)
        D, C = b.modified_duration(y0), b.convexity(y0)
        full, dur, durc = [], [], []
        for s in shifts:
            p = b.price(curve.shifted(shift_profile(s)))
            dy = b.ytm(p) - y0
            full.append(100 * (p / p0 - 1))
            dur.append(100 * (-D * dy))
            durc.append(100 * (-D * dy + 0.5 * C * dy * dy))
        ax.plot(shifts, full, color=S1, label="Full repricing")
        ax.plot(shifts, dur, color=S2, linestyle="--", label="Duration only")
        ax.plot(shifts, durc, color=S3, linestyle=":", label="Duration + convexity")
        ax.axhline(0, color=TEXT2, linewidth=0.8)
        ax.axvline(0, color=TEXT2, linewidth=0.8)
        ax.set_title(b.name, fontsize=11)
        ax.set_xlabel("Parallel shift (bp)")
        ax.text(0.97, 0.95, f"Mod. dur. {D:.2f}\nConvexity {C:.0f}", transform=ax.transAxes,
                ha="right", va="top", fontsize=9, color=TEXT2)
    np.atleast_1d(axes)[0].set_ylabel("Price change (%)")
    np.atleast_1d(axes)[0].legend(loc="lower left", fontsize=8)
    fig.suptitle("Bond price vs. parallel rate shift: convexity makes losses smaller and gains bigger",
                 x=0.01, ha="left", fontweight="bold", color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def scenario_heatmap(results: pd.DataFrame, path: Path):
    order_s = list(dict.fromkeys(results["scenario"]))
    order_b = list(dict.fromkeys(results["bond"]))
    m = results.pivot(index="scenario", columns="bond", values="pct_change").loc[order_s, order_b]
    lim = np.abs(m.values).max()
    fig, ax = plt.subplots(figsize=(9, 7))
    ax.imshow(m.values, cmap=DIVERGING, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
    ax.grid(False)
    ax.set_xticks(range(len(order_b)), order_b)
    ax.set_yticks(range(len(order_s)), order_s)
    ax.xaxis.tick_top()
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            v = m.values[i, j]
            ax.text(j, i, f"{v:+.2f}%", ha="center", va="center", fontsize=9,
                    color="white" if abs(v) > 0.55 * lim else TEXT)
    ax.set_title("Price change (%) by scenario  (blue = gain, red = loss)", pad=30)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def krd_chart(curve: YieldCurve, bonds: list[Bond], path: Path):
    krds = {b.name: b.key_rate_durations(curve) for b in bonds}
    keys = list(next(iter(krds.values())))
    x = np.arange(len(keys))
    w = 0.8 / len(bonds)
    fig, ax = plt.subplots(figsize=(10, 4.8))
    for i, (name, col) in enumerate(zip(krds, [S1, S2, S3, S4])):
        ax.bar(x + (i - (len(bonds) - 1) / 2) * w, [krds[name][k] for k in keys], w * 0.9,
               color=col, label=name)
    ax.set_xticks(x, keys)
    ax.set_xlabel("Key rate")
    ax.set_ylabel("Key rate duration")
    ax.set_title("Where along the curve each bond's rate risk sits")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
