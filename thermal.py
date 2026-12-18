"""Thermal network for one side of the fixture. All lengths are SI unless marked mm."""

from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
from scipy.linalg import eigh

AREA = 0.012**2         # m², projected area of the pad
FACE = 0.025**2         # m², face of one copper block
COPPER_CV = 8910 * 385  # J/(m³ K)
C = FACE * 0.010 * COPPER_CV
PAD_CV = 1.8e6          # assumed volumetric heat capacity, J/(m³ K)
K_AIR = 0.026           # W/(m K)
GAPS = (1.10, 1.40)     # mm


@dataclass(frozen=True)
class Pad:
    name: str
    k: float              # bulk conductivity in W/(m K)
    free_mm: float        # thickness before compression
    rc_min: float         # limiting contact resistance of both faces, m² K/W
    rc_span: float        # excess contact resistance at zero strain, m² K/W
    strain_scale: float


# Hypothetical materials. F6 and S3 have the same thickness. H6 falls short at 1.40 mm.
F6 = Pad("F6", 6.0, 1.53, 4e-5, 1.25e-3, 0.0875)
S3 = Pad("S3", 3.2, 1.53, 6e-5, 1.7e-4, 0.065)
H6 = Pad("H6", 6.0, 1.36, 6e-5, 2.4e-4, 0.065)


class Joint(NamedTuple):
    thickness: float
    contact: float
    air: float
    conductance: float


def joint(pad, gap_mm, contact_factor=1.0):
    """Put the bulk layer, two contacts and any remaining air in series."""
    inputs = (gap_mm, pad.free_mm, pad.k, pad.strain_scale, contact_factor)
    if not all(np.isfinite(x) and x > 0 for x in inputs):
        raise ValueError("Gap, thickness, conductivity and scales must be positive")
    if pad.rc_min < 0 or pad.rc_span < 0:
        raise ValueError("Negative contact resistance")

    thickness = min(gap_mm, pad.free_mm) * 1e-3
    strain = max(0, 1 - gap_mm / pad.free_mm)
    contact = (pad.rc_min + pad.rc_span * np.exp(-strain / pad.strain_scale)) * contact_factor
    air = max(0, gap_mm - pad.free_mm) * 1e-3 / K_AIR
    conductance = AREA / (thickness / pad.k + contact + air)
    return Joint(thickness, contact, air, conductance)


def background(gap_mm):
    """Estimated parallel paths outside the sample window, W/K."""
    if gap_mm <= 0.8:
        raise ValueError("The guide is 0.80 mm thick")
    gap = gap_mm * 1e-3
    stops = 0.19 * 36e-6 / gap
    guide = 305e-6 / (0.0008 / 0.20 + (gap - 0.0008) / K_AIR)
    open_area = FACE - AREA - 341e-6
    return stops + guide + open_area * K_AIR / gap + 0.001


def system(pad, gap_mm, n=10, cap=(C, C), loss=(0.018, 0.018), bg=None,
           contact_factor=1.0):
    """Build M dT/dt = -K T. The first and last nodes are the copper blocks.

    M is diagonal, so only the diagonal is returned. Temperatures are relative
    to ambient. Use pad=None for the empty run at the same gap.
    """
    if n < 1 or min(cap) <= 0 or min(loss) < 0 or gap_mm <= 0:
        raise ValueError("Check the mesh, heat capacities, losses and gap")
    if bg is None:
        bg = background(gap_mm)
    if bg < 0:
        raise ValueError("Negative bypass conductance")
    if pad is None:
        n = 0

    m = np.empty(n + 2)
    m[0], m[-1] = cap
    K = np.zeros((n + 2, n + 2))

    def link(i, j, conductance):
        # The heat leaving node i enters node j.
        K[i, i] += conductance
        K[j, j] += conductance
        K[i, j] -= conductance
        K[j, i] -= conductance

    if pad is None:
        bg += AREA * K_AIR / (gap_mm * 1e-3)
    else:
        d, rc, air, _ = joint(pad, gap_mm, contact_factor)
        m[1:-1] = PAD_CV * AREA * d / n
        cell = d / (n * pad.k)
        # Each end cell contributes half a cell. Put any clearance at the top.
        link(0, 1, AREA / (cell / 2 + rc / 2 + air))
        for j in range(1, n):
            link(j, j + 1, AREA / cell)
        link(n, n + 1, AREA / (cell / 2 + rc / 2))

    link(0, n + 1, bg)
    K[0, 0] += loss[0]
    K[-1, -1] += loss[1]
    return m, K


def trace(times, pad, gap_mm, initial=11.0, lag=0.75, **kwargs):
    """Warm and cool readings above ambient (K). Only the top block starts warm."""
    t = np.atleast_1d(times)[:, None]
    if lag < 0 or np.any(t < 0):
        raise ValueError("Time and sensor lag must be nonnegative")

    m, K = system(pad, gap_mm, **kwargs)
    rates, modes = eigh(K, np.diag(m))
    weights = modes[[0, -1]] * (modes[0] * m[0] * initial)
    decay = np.exp(-t * rates)

    if lag > 0:
        # First-order probe response. When the two rates coincide the
        # convolution integral tends to (t / lag) * exp(-t / lag).
        denom = 1 - rates * lag
        sensor = np.exp(-t / lag)
        limit = np.broadcast_to(sensor * t / lag, decay.shape).copy()
        decay = sensor + np.divide(decay - sensor, denom, out=limit,
                                   where=np.abs(denom) > 1e-8)

    return decay @ weights.T
