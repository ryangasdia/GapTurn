"""Simulate paired runs and check how much swapping the fixture helps."""

import argparse
import csv
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import numpy as np

from .fit import COLUMNS, compare
from .thermal import C, F6, GAPS, H6, S3, background, joint, trace


def simulate(pad, rng, t, free_mm=None, swap=True):
    """Simulate one lot, keeping the same blocks, probes and stops for four runs."""
    noise = rng.normal
    gaps = np.array(GAPS) + noise(0, 0.008, 2)
    caps = C * np.array([0.978, 1.022]) * (1 + noise(0, 0.004, 2))
    gains = 1 + noise(0, 0.002, 4)
    offsets = noise(0, 0.015, 4)
    if free_mm is None:
        free_mm = pad.free_mm + noise(0, 0.024)

    runs = {}
    for position in "AB":
        for kind in ("empty", "pad"):
            channels = []
            for i in range(2):
                gap = gaps[i if position == "A" or not swap else 1 - i] + noise(0, 0.003)
                sample = None
                if kind == "pad":
                    # Each cut piece comes from the same sheet but has local variation.
                    sample = replace(pad, free_mm=free_mm + noise(0, 0.008),
                                     k=pad.k * np.exp(noise(0, 0.04)))
                readings = trace(
                    t + rng.uniform(1, 9), sample, gap,
                    initial=rng.uniform(9, 13), lag=rng.uniform(0.35, 1.35),
                    cap=(caps[i], caps[i]), loss=np.maximum(0.003, noise(0.018, 0.002, 2)),
                    bg=background(gap) * np.exp(noise(0, 0.045)),
                    contact_factor=np.exp(noise(0, 0.12)),
                )
                channels.append(readings)

            x = np.column_stack(channels)
            temp = 22 + x * gains + offsets + noise(0, 0.018, x.shape)
            runs[f"{kind}_{position}"] = t, temp
    return runs, free_mm


def save_traces(folder, runs):
    folder.mkdir(parents=True)
    for name, (times, temps) in runs.items():
        np.savetxt(folder / f"{name}.csv", np.column_stack((times, temps)),
                   fmt="%.6f", delimiter=",", header=",".join(COLUMNS), comments="")


def run(count, seed, out=None):
    """Compare estimates to the noiseless prediction at each lot's free thickness."""
    if count < 1:
        raise ValueError("At least one replicate is required")
    if out is not None:
        out.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(seed)
    batches = {}
    for pad in (H6, S3, F6):
        # One high-rate example per case. Keep the random stream identical
        # whether or not the caller chooses to write these traces.
        example, _ = simulate(pad, rng, np.arange(481) * 0.25, pad.free_mm)
        if out is not None:
            save_traces(out / pad.name.lower(), example)

        rows = []
        for i in range(count):
            # Repeat with identical random draws, but leave the card in A.
            # That control gets the same number of coupons and measurements.
            control_rng = deepcopy(rng)
            runs, free = simulate(pad, rng, np.arange(121.0))
            fixed, _ = simulate(pad, control_rng, np.arange(121.0), swap=False)
            # The fitter expects tight on the right in B. Relabel the second
            # fixed run so its two tight readings still end up in the same group.
            for name in ("empty_B", "pad_B"):
                times, values = fixed[name]
                fixed[name] = times, values[:, [2, 3, 0, 1]]
            repeat_ratio = compare(fixed)["retention"]
            lot = replace(pad, free_mm=free)
            tight, wide = (joint(lot, g).conductance for g in GAPS)
            rows.append({"case": pad.name, "replicate": i, "lot_mm": free,
                         "ideal_ratio": wide / tight, "repeat_A": repeat_ratio, **compare(runs)})
        batches[pad.name] = rows

    if out is not None:
        with (out / "trials.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            for batch in batches.values():
                writer.writerows(batch)
    return batches


def summarize(batches):
    print("Median absolute error in the wide/tight ratio")
    print("Pad        A only       A + A        A + B")
    for name, rows in batches.items():
        errors = []
        for key in ("orientation_A", "repeat_A", "retention"):
            errors.append(np.median([abs(r[key] - r["ideal_ratio"]) for r in rows]))
        print(f"{name}      {errors[0]:8.4f}    {errors[1]:8.4f}     {errors[2]:8.4f}")

    for name in ("F6", "H6"):
        swaps = sum(a["tight_W_K"] > b["tight_W_K"] and a["wide_W_K"] < b["wide_W_K"]
                    for a, b in zip(batches[name], batches["S3"]))
        print(f"{name} wins tight, S3 wins wide in {swaps}/{len(batches[name])} pairs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=1000, help="replicates per pad")
    parser.add_argument("--seed", type=int, default=271828)
    parser.add_argument("--out", type=Path, help="new directory for traces and trial table")
    args = parser.parse_args()
    if args.out and args.out.exists():
        parser.error("Choose a new output directory")
    if args.count < 1 or args.seed < 0:
        parser.error("Use a positive count and a nonnegative seed")
    summarize(run(args.count, args.seed, args.out))
