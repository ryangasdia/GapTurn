"""Offline checks of the firmware protocol and the divider conversion."""

import io
import runpy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from hardware.logger import calibrate, convert, receive, validate

FIRMWARE = Path(__file__).resolve().parents[1] / "hardware" / "pico" / "main.py"


def adc(temp):
    """Ideal 10 kOhm NTC, beta = 3950 K, balanced at 25 C."""
    ratio = np.exp(3950 * (1 / (temp + 273.15) - 1 / 298.15))
    code = round(3.3 * ratio / (1 + ratio) / 0.000125)
    return np.column_stack((np.arange(481) * 250, np.full((481, 4), code)))


class LoggerTests(unittest.TestCase):
    def test_temperature_round_trip(self):
        cal = calibrate(adc(18), adc(37), 18, 37, 3.3)
        for t in (20, 25, 30, 34):
            np.testing.assert_allclose(convert(adc(t), cal)[1], t, atol=0.005)
        with self.assertRaises(ValueError):
            convert(adc(42), cal)

    def test_bad_capture(self):
        with self.assertRaises(ValueError):
            validate(adc(22)[1:])
        with self.assertRaises(ValueError):
            calibrate(adc(34), adc(18), 18, 34, 3.3)
        with self.assertRaises(ValueError):
            validate(np.zeros((481, 5)))

    def test_firmware_to_host(self):
        commands = []

        class Bus:
            def writeto_mem(self, addr, reg, data):
                assert (addr, reg) == (0x48, 1)
                commands.append(int.from_bytes(data, "big"))

            def readfrom_mem(self, addr, reg, length):
                assert (addr, length) == (0x48, 2)
                return (0x8000 if reg else 13200).to_bytes(2, "big")

        class Clock:
            ticks = 0

            def ticks_ms(self):
                return self.ticks

            def sleep_ms(self, duration):
                self.ticks += duration

            def ticks_diff(self, later, earlier):
                return later - earlier

        machine = SimpleNamespace(Pin=int, I2C=lambda *args, **kwargs: Bus())
        output = io.StringIO()
        with patch.dict(sys.modules, {"machine": machine, "time": Clock()}):
            with patch("sys.stdout", output):
                runpy.run_path(str(FIRMWARE))["acquire"]()
        self.assertEqual(commands, [0xC383, 0xD383, 0xE383, 0xF383] * 481)
        buffer = io.BytesIO(output.getvalue().encode())
        port = SimpleNamespace(write=lambda _: None, readline=buffer.readline)
        np.testing.assert_array_equal(receive(port), adc(25))

    def test_serial_abort(self):
        port = SimpleNamespace(write=lambda _: None, readline=lambda: b"ERROR timeout")
        with self.assertRaises(RuntimeError):
            receive(port)
