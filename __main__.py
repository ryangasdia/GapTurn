"""Compare two hypothetical pad materials and a lower-resistance control."""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

from .thermal import F6, GAPS, S3, joint

CONTROL = replace(F6, name="F6 control", rc_span=250e-6)


def crossover(first, second):
    """Locate a sign change between the two stops, if present."""
    def difference(g):
        return joint(first, g).conductance - joint(second, g).conductance

    low, high = GAPS
    if difference(low) * difference(high) > 0:
        return None
    return brentq(difference, low, high)


def plot(path):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.0), sharey=True, layout="constrained")
    gaps = np.linspace(1.02, 1.48, 201)
    for ax, pad in zip(axes, (F6, CONTROL)):
        title = "Stronger contact penalty" if pad == F6 else "Weaker contact penalty"
        ax.set_title(title, loc="left", fontsize=13, weight="bold", pad=14)
        for g in GAPS:
            ax.axvline(g, color="#a2afb8", lw=0.9, ls=(0, (4, 4)))
        for material, color, style in [(pad, "#b1441f", "-"), (S3, "#146980", "--")]:
            y = [joint(material, g).conductance for g in gaps]
            ax.plot(gaps, y, style, color=color, lw=2.5, label=material.name)
            ax.scatter(GAPS, [joint(material, g).conductance for g in GAPS],
                       s=48, zorder=3, color=color, edgecolors="white")
        cross = crossover(pad, S3)
        if cross is not None:
            ax.annotate(f"{cross:.3f} mm", (cross, joint(pad, cross).conductance),
                        xytext=(1.31, 0.47), color="#25384a",
                        arrowprops={"arrowstyle": "-", "color": "#70818a"})
        ax.set(xlim=(1.01, 1.49), ylim=(0.09, 0.72), xlabel="Gap (mm)",
               xticks=[1.1, 1.2, 1.3, 1.4])
        ax.grid(axis="y", color="#e7edef")
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#acbac1")
        ax.tick_params(length=0, pad=7)
        ax.legend(frameon=True, framealpha=1, edgecolor="none", loc="upper right")
    axes[0].set_ylabel("Joint conductance (W/K)")
    path.parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(path, dpi=165, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", type=Path, help="save the comparison figure")
    args = parser.parse_args()
    print("Modeled conductance (W/K) for 12 x 12 mm pads")
    print("Pad           1.10 mm   1.40 mm   Wide/tight")
    for pad in (F6, S3, CONTROL):
        tight, wide = (joint(pad, g).conductance for g in GAPS)
        print(f"{pad.name:12}  {tight:7.3f}   {wide:7.3f}   {wide/tight:9.1%}")
    print(f"F6 and S3 cross at {crossover(F6, S3):.3f} mm")
    if args.plot:
        plot(args.plot)


if __name__ == "__main__":
    main()
