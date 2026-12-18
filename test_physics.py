"""Check the numerical model against independent limits."""

import unittest

import numpy as np
from scipy.linalg import expm

from gapturn.__main__ import CONTROL, crossover
from gapturn.fit import decay
from gapturn.spreading import spread
from gapturn.thermal import AREA, C, F6, GAPS, H6, K_AIR, PAD_CV, S3, joint, system, trace


class ThermalTests(unittest.TestCase):
    def test_short_pad_leaves_air(self):
        self.assertAlmostEqual(joint(H6, 1.40).air, 40e-6 / K_AIR)
        self.assertEqual(joint(H6, 1.10).air, 0)

    def test_contact_control(self):
        self.assertAlmostEqual(crossover(F6, S3), 1.30156, places=5)
        self.assertIsNone(crossover(CONTROL, S3))
        for gap in GAPS:
            self.assertGreater(joint(CONTROL, gap).conductance, joint(S3, gap).conductance)

    def test_isolated_stack_conserves_energy(self):
        mass, K = system(S3, 1.10, loss=(0, 0))
        np.testing.assert_allclose(K.sum(axis=1), 0, atol=2e-14)
        self.assertGreater(np.linalg.eigvalsh(K).min(), -1e-12)
        self.assertAlmostEqual(mass[1:-1].sum(), PAD_CV * AREA * 0.0011)
        self.assertAlmostEqual(mass[0], 21.4396875)

    def test_modal_solution_against_matrix_exponential(self):
        m, K = system(F6, 1.40)
        for t in (0, 0.06, 1, 25, 100):
            expected = expm(-t * K / m[:, None])[[0, -1], 0] * 11
            np.testing.assert_allclose(trace([t], F6, 1.40, lag=0)[0], expected, atol=1e-9)

    def test_empty_pair_has_known_rate(self):
        t = np.arange(121.0)
        hot, cold = trace(t, None, 1.10, bg=0.02, lag=0).T
        expected = (2 * (0.02 + K_AIR * AREA / 0.0011) + 0.018) / C
        self.assertAlmostEqual(decay(t, hot - cold)[0], expected, places=9)

    def test_probe_time_constant_matches_thermal_mode(self):
        t = np.arange(21.0)
        rate = 2 * (0.02 + K_AIR * AREA / 0.0011) / C
        hot, cold = trace(t, None, 1.10, bg=0.02, lag=1/rate, loss=(0, 0)).T
        expected = 11 * (1 + rate * t) * np.exp(-rate * t)
        np.testing.assert_allclose(hot - cold, expected, atol=1e-10)

    def test_pad_grid_convergence(self):
        t = np.arange(8, 81)
        for pad in (F6, S3, H6):
            for gap in GAPS:
                np.testing.assert_allclose(trace(t, pad, gap, n=10), trace(t, pad, gap, n=40),
                                           atol=0.002, rtol=0)

    def test_copper_conductivity_limit(self):
        self.assertAlmostEqual(spread(0.5, 4, 39000), 0.5, delta=0.0004)
        self.assertLess(spread(0.5, 4, 390), 0.5)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            joint(S3, 0)
        with self.assertRaises(ValueError):
            system(F6, 1.1, n=0)
        with self.assertRaises(ValueError):
            trace([-1], F6, 1.4)
