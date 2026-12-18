import tempfile
import unittest
from pathlib import Path

import numpy as np

from gapturn.fit import compare, decay, load
from gapturn.study import run, simulate
from gapturn.thermal import F6

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "f6"


class FittingTests(unittest.TestCase):
    def test_reference_example(self):
        result = compare(load(EXAMPLE))
        self.assertAlmostEqual(result["tight_W_K"], 0.533492, places=6)
        self.assertAlmostEqual(result["wide_W_K"], 0.210394, places=6)
        self.assertAlmostEqual(result["retention"], 0.394371, places=6)
        self.assertFalse(result["review_residual"])

    def test_ratio_identity(self):
        result = compare(load(EXAMPLE))
        product = result["orientation_A"] * result["orientation_B"]
        self.assertAlmostEqual(result["retention"]**2, product)

    def test_rejects_corrupt_time_axis(self):
        for value in (-1, np.nan, 10):
            runs = load(EXAMPLE)
            runs["pad_A"][0][2] = value
            with self.assertRaises(ValueError):
                compare(runs)

    def test_rejects_weak_contrast(self):
        t = np.arange(121.0)
        with self.assertRaises(ValueError):
            decay(t, np.exp(-0.01 * t))

    def test_residual_flag(self):
        runs = load(EXAMPLE)
        runs["pad_A"][1][75:85, 0] += 1
        self.assertTrue(compare(runs)["review_residual"])

    def test_control_has_identical_first_run(self):
        t = np.arange(121.0)
        swapped, _ = simulate(F6, np.random.default_rng(3), t)
        fixed, _ = simulate(F6, np.random.default_rng(3), t, swap=False)
        for kind in ("pad", "empty"):
            np.testing.assert_array_equal(swapped[kind + "_A"][1], fixed[kind + "_A"][1])
            self.assertFalse(np.allclose(swapped[kind + "_B"][1], fixed[kind + "_B"][1]))

    def test_optional_export_does_not_change_study(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "runs"
            self.assertEqual(run(2, 11), run(2, 11, folder))
            self.assertEqual(len(load(folder / "f6")), 4)
            with self.assertRaises(FileExistsError):
                run(2, 11, folder)
