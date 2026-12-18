"""Capture, calibrate and convert four thermistor channels on the host computer."""

import argparse
import json
from pathlib import Path

import numpy as np

HEADER = "ms,Lh,Lc,Rh,Rc"


def receive(port):
    def read():
        line = port.readline().strip().decode("ascii")
        if line.startswith("ERROR"):
            raise RuntimeError(line)
        return line

    port.write(b"GO\n")
    for _ in range(12):
        if read() == HEADER:
            break
    else:
        raise RuntimeError("No header from Pico")

    rows = [[int(value) for value in read().split(",")] for _ in range(481)]
    if read() != "END":
        raise ValueError("Truncated capture")
    return validate(np.asarray(rows))


def validate(data):
    if data.shape != (481, 5) or not np.isfinite(data).all():
        raise ValueError("Expected 481 frames of four readings plus timestamps")
    dt = np.diff(data[:, 0])
    if dt.min() <= 0 or dt.max() > 500:
        raise ValueError("Check sampling times")
    if data[:, 1:].min() < 400 or data[:, 1:].max() > 25700:
        raise ValueError("Unexpected ADC code")
    return data


def raw(path):
    with path.open() as file:
        if file.readline().strip() != HEADER:
            raise ValueError("Expected raw Pico counts")
        return validate(np.loadtxt(file, delimiter=","))


def log_ratio(codes, supply):
    voltage = codes * 0.000125
    if not 3.1 < supply < 3.5 or voltage.max() >= supply:
        raise ValueError("Check the measured divider supply")
    return np.log(voltage / (supply - voltage))


def calibrate(low, high, t1, t2, supply):
    """Fit 1/T vs log(R/R_fixed) per channel using the last 30 seconds."""
    if not 5 <= t1 < t2 <= 45 or t2 - t1 < 8:
        raise ValueError("Use two points between 5 and 45 C at least 8 K apart")
    cold = validate(low)[-120:, 1:]
    warm = validate(high)[-120:, 1:]
    if max(cold.std(0).max(), warm.std(0).max()) > 12:
        raise ValueError("Reference still drifting or noisy")

    x = log_ratio(cold.mean(0), supply)
    y = log_ratio(warm.mean(0), supply)
    if np.any(x <= y):
        raise ValueError("Check the divider orientation and reference labels")
    slope = (1 / (t1 + 273.15) - 1 / (t2 + 273.15)) / (x - y)
    if np.any((1 / slope < 2500) | (1 / slope > 5200)):
        raise ValueError("Unexpected thermistor beta")
    intercept = 1 / (t1 + 273.15) - slope * x
    return {"vcc": supply, "alpha": intercept.tolist(), "slope": slope.tolist(),
            "span": [t1, t2]}


def convert(data, calibration):
    validate(data)
    t = (data[:, 0] - data[0, 0]) / 1000
    x = log_ratio(data[:, 1:], calibration["vcc"])
    temp = 1 / (np.array(calibration["alpha"]) + calibration["slope"] * x) - 273.15
    low, high = calibration["span"]
    if not np.isfinite(temp).all() or temp.min() < low - 0.5 or temp.max() > high + 0.5:
        raise ValueError("Temperature outside calibration range")
    return t, temp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    capture = sub.add_parser("capture")
    capture.add_argument("port")
    cal = sub.add_parser("calibrate")
    cal.add_argument("low", type=Path)
    cal.add_argument("high", type=Path)
    cal.add_argument("t1", type=float)
    cal.add_argument("t2", type=float)
    cal.add_argument("supply", type=float)
    export = sub.add_parser("convert")
    export.add_argument("raw", type=Path)
    export.add_argument("cal", type=Path)
    for cmd in (capture, cal, export):
        cmd.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")

    if args.command == "capture":
        import serial

        with serial.Serial(args.port, 115200, timeout=2) as port:
            port.reset_input_buffer()
            data = receive(port)
        with args.output.open("x") as file:
            np.savetxt(file, data, fmt="%d", delimiter=",", header=HEADER, comments="")
    elif args.command == "calibrate":
        fit = calibrate(raw(args.low), raw(args.high), args.t1, args.t2, args.supply)
        with args.output.open("x") as file:
            json.dump(fit, file, indent=2)
    else:
        times, temps = convert(raw(args.raw), json.loads(args.cal.read_text()))
        with args.output.open("x") as file:
            np.savetxt(file, np.column_stack((times, temps)), delimiter=",", fmt="%.6f",
                       header="t_s,Lh_C,Lc_C,Rh_C,Rc_C", comments="")


if __name__ == "__main__":
    main()
