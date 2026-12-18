"""3D check on the assumption of uniform copper temperature."""

import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import eigsh

from .thermal import AREA, C, COPPER_CV


def spread(conductance, n=6, k_cu=390.0):
    """Find the slowest antisymmetric mode of a pair of copper blocks.

    The midplane between blocks is a temperature node for this mode. Only
    one block and one quadrant of its footprint are needed. No external
    losses, pad heat storage or peripheral heat paths in this check.
    """
    if n < 1 or min(conductance, k_cu) <= 0:
        raise ValueError("Expected a positive mesh size and conductances")

    # Put a cell boundary exactly at the edge of the 12 mm square pad.
    widths = np.repeat([0.006 / n, 0.0065 / n], n)
    depth = 0.010 / n
    dx, dy, dz = np.meshgrid(widths, widths, np.full(n, depth), indexing="ij")
    volume = dx * dy * dz
    index = np.arange(volume.size).reshape(volume.shape)
    rows, cols, values = [], [], []

    def add(i, j, coeff):
        rows.extend(i.ravel())
        cols.extend(j.ravel())
        values.extend(coeff.ravel())

    for axis, size in enumerate((dx, dy, dz)):
        # Pair each cell with the next one along this axis.
        left = (slice(None),) * axis + (slice(None, -1),)
        right = (slice(None),) * axis + (slice(1, None),)
        face_area = (volume / size)[left]
        link = k_cu * face_area * 2 / (size[left] + size[right])
        i, j = index[left], index[right]
        add(i, i, link)
        add(j, j, link)
        add(i, j, -link)
        add(j, i, -link)

    patch = index[:n, :n, 0]
    resistance = AREA / (2 * conductance) + depth / (2 * k_cu)
    add(patch, patch, np.full(patch.shape, (0.006 / n)**2 / resistance))

    K = coo_matrix((values, (rows, cols)), shape=(index.size, index.size)).tocsc()
    M = diags(COPPER_CV * volume.ravel(), format="csc")
    rate = eigsh(K, k=1, M=M, sigma=0, tol=1e-10, v0=np.ones(index.size),
                 return_eigenvectors=False)[0]
    return float(C * rate / 2)
