"""Estimate joint conductance from warm/cool traces in two card positions."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar

from .thermal import AREA, C, GAPS, K_AIR

COLUMNS = ("t_s", "Lh_C", "Lc_C", "Rh_C", "Rc_C")


def decay(t, difference, window=(8, 80)):
    """Fit D exp(-rate * t) in temperature space. Return rate (1/s) and RMS (K)."""
    start, stop = window
    if not 0 <= start < stop:
        raise ValueError("Invalid fit window")
    use = (t >= start) & (t <= stop)
    x = t[use] - start
    y = difference[use]
    if len(x) < 40 or np.ptp(x) < 0.95 * (stop - start) or not np.isfinite(y).all():
        raise ValueError("Incomplete fit window")
    if y[:5].mean() < 2:
        raise ValueError("Low temperature contrast or reversed channels")

    def squared_error(rate):
        # For a given rate the least-squares amplitude is just a projection.
        basis = np.exp(-rate * x)
        amplitude = (basis @ y) / (basis @ basis)
        residual = y - amplitude * basis
        return residual @ residual

    fit = minimize_scalar(squared_error, method="bounded", bounds=(1e-6, 0.30),
                          options={"xatol": 1e-12})
    if not fit.success or not 1.1e-6 < fit.x < 0.299:
        raise ValueError("Decay outside search range")
    return float(fit.x), float(np.sqrt(fit.fun / len(y)))


def load(folder):
    """Read calibrated temperatures in the order left hot/cold, right hot/cold."""
    runs = {}
    for side in "AB":
        for kind in ("empty", "pad"):
            name = f"{kind}_{side}"
            path = Path(folder) / f"{name}.csv"
            rows = np.genfromtxt(path, delimiter=",", names=True, ndmin=1)
            if rows.dtype.names != COLUMNS:
                raise ValueError(f"Unexpected columns in {path}")
            runs[name] = rows["t_s"], np.column_stack([rows[k] for k in COLUMNS[1:]])
    return runs


def compare(runs, capacity=(C, C), window=(8, 80)):
    """Correct each side with its own blank before taking geometric means."""
    if len(capacity) != 2 or not all(np.isfinite(c) and c > 0 for c in capacity):
        raise ValueError("Provide two positive heat capacities")
    rates = {}
    errors = []
    for name in ("empty_A", "pad_A", "empty_B", "pad_B"):
        t, temps = runs[name]
        if t.ndim != 1 or len(t) < 2 or temps.shape != (len(t), 4):
            raise ValueError(f"Malformed capture in {name}")
        if not np.isfinite(t).all() or not np.isfinite(temps).all():
            raise ValueError(f"Nonfinite value in {name}")
        if (np.diff(t) <= 0).any() or np.diff(t).max() > 1.001:
            raise ValueError(f"Bad timestamp or dropout in {name}")

        for i, side in enumerate("LR"):
            difference = temps[:, 2 * i] - temps[:, 2 * i + 1]
            rates[name, side], rms = decay(t, difference, window)
            errors.append(rms)

    cells = {}
    for i, side in enumerate("LR"):
        # With the card in position A, left is tight. Position B reverses this.
        positions = "AB" if side == "L" else "BA"
        for gap, label, pos in zip(GAPS, ("tight", "wide"), positions):
            delta = rates["pad_" + pos, side] - rates["empty_" + pos, side]
            # Restore the central air path removed by subtracting the blank.
            g = capacity[i] * delta / 2 + K_AIR * AREA / (gap * 1e-3)
            if g <= 0:
                raise ValueError(f"Nonpositive conductance for {side} {label}")
            cells[f"{side}_{label}"] = float(g)

    tight = np.sqrt(cells["L_tight"] * cells["R_tight"])
    wide = np.sqrt(cells["L_wide"] * cells["R_wide"])
    a = cells["R_wide"] / cells["L_tight"]
    b = cells["L_wide"] / cells["R_tight"]
    return {
        **cells,
        "tight_W_K": float(tight),
        "wide_W_K": float(wide),
        "retention": float(wide / tight),
        "orientation_A": a,
        "orientation_B": b,
        "contrast_log": float(np.log(a / b) / 2),
        "max_rms_K": max(errors),
        "review_residual": max(errors) > 0.06,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--window", nargs=2, type=float, default=(8, 80), metavar=("START", "STOP"))
    parser.add_argument("--capacity", nargs=2, type=float, default=(C, C), help="J/K, left and right")
    args = parser.parse_args()
    print(json.dumps(compare(load(args.folder), args.capacity, args.window), indent=2))
