"""Scalefactors and the uniform quantizer.

Scalefactor: one number per band. It is the largest absolute value in
the band, rounded UP to the next step of a 1.5 dB table, so it is never
smaller than the real maximum. We send only its 6-bit index (0 .. 63).

Quantizer: midtread uniform quantizer. "Midtread" means 0 is one of the
output levels, so small values become exactly 0.
With b bits there are 2^b - 1 levels: -L .. 0 .. +L, with L = 2^(b-1) - 1.
The range [-sf, +sf] is cut into 2^b - 1 equal steps:
    step = 2 * sf / (2^b - 1)
    q = round(x / step), clipped to [-L, L]
    x_hat = q * step
b is in {0, 2, 3, ..., 15}. b = 1 is not used (it would give only one
level, 0). b = 0 means the whole band is set to zero.
"""

import numpy as np

from .bands import BAND_HI, BAND_LO, NUM_BANDS, band_max
from .constants import NUM_COEFFS, SF_INDEX_BITS
from .mdct import WINDOW

SF_STEP_DB = 1.5
NUM_SF = 2 ** SF_INDEX_BITS              # 64 indexes

# Largest possible |MDCT coefficient| for input in [-1, 1]:
# |X[k]| <= sum(w[n] * |x[n]|) <= sum(w) ~ 1303.8. This is index 63.
MDCT_MAX_ABS = float(WINDOW.sum())
SF_TABLE = MDCT_MAX_ABS * 10.0 ** (-SF_STEP_DB * (NUM_SF - 1 - np.arange(NUM_SF)) / 20.0)

ALLOWED_BITS = (0,) + tuple(range(2, 16))   # 0, 2, 3, ..., 15
MAX_BITS = 15


def scalefactor_index(peak):
    """Index of the smallest table value that is >= peak.

    Input: band peaks (any shape), >= 0. Output: int indexes in 0 .. 63.
    Peaks above the table top get 63 (only for input outside [-1, 1]).
    """
    idx = np.searchsorted(SF_TABLE, np.asarray(peak, dtype=np.float64), side="left")
    return np.minimum(idx, NUM_SF - 1).astype(np.int64)


def band_scalefactors(coeffs):
    """Scalefactor indexes for one frame. Input (1024,), output (49,) ints."""
    return scalefactor_index(band_max(np.abs(coeffs)))


def num_levels_half(bits):
    """L = 2^(b-1) - 1, the largest |q| for b bits (0 when b = 0)."""
    bits = np.asarray(bits)
    return np.where(bits >= 2, 2 ** (np.maximum(bits, 1) - 1) - 1, 0)


def step_size(sf, bits):
    """Quantizer step for scalefactor value sf and b bits (b >= 2)."""
    return 2.0 * np.asarray(sf, dtype=np.float64) / (2.0 ** np.asarray(bits) - 1.0)


def quantize(x, sf, bits):
    """Quantize the values of one band. Returns ints in [-L, L]."""
    if bits not in ALLOWED_BITS:
        raise ValueError(f"bits must be one of {ALLOWED_BITS}, got {bits}")
    x = np.asarray(x, dtype=np.float64)
    if bits == 0:
        return np.zeros(x.shape, dtype=np.int64)
    half = int(num_levels_half(bits))
    q = np.rint(x / step_size(sf, bits)).astype(np.int64)
    return np.clip(q, -half, half)


def dequantize(q, sf, bits):
    """Turn quantized ints back into values."""
    if bits == 0:
        return np.zeros(np.shape(q))
    return np.asarray(q, dtype=np.float64) * step_size(sf, bits)


def quantize_frame(coeffs, bits, sf_idx):
    """Quantize one frame.

    Input: coeffs (1024,), bits (49,), sf_idx (49,).
    Output: list of 49 int arrays (one per band; empty when bits = 0).
    """
    out = []
    for b in range(NUM_BANDS):
        if bits[b] == 0:
            out.append(np.zeros(0, dtype=np.int64))
        else:
            band = coeffs[BAND_LO[b]:BAND_HI[b]]
            out.append(quantize(band, SF_TABLE[sf_idx[b]], int(bits[b])))
    return out


def dequantize_frame(bits, sf_idx, q_bands):
    """Rebuild one frame of MDCT coefficients. Output shape (1024,)."""
    coeffs = np.zeros(NUM_COEFFS)
    for b in range(NUM_BANDS):
        if bits[b] > 0:
            coeffs[BAND_LO[b]:BAND_HI[b]] = dequantize(q_bands[b], SF_TABLE[sf_idx[b]], int(bits[b]))
    return coeffs
