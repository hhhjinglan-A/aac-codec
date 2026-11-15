"""Frequency bands (scalefactor bands).

We group the 1024 MDCT coefficients into 49 bands.
Each band shares one scalefactor and one bit allocation.
The table is the AAC table for 48 kHz and long windows
(swb_offset_long_48 in ISO/IEC 14496-3). Low bands are narrow
(4 bins), high bands are wide (32 or 96 bins), like the ear.

Bark is a scale of frequency that follows the ear's "critical bands".
One Bark is about one critical band.
"""

import numpy as np

from .constants import FS, NUM_COEFFS

# Band edges in MDCT bins. Band b is bins BAND_EDGES[b] .. BAND_EDGES[b+1]-1.
BAND_EDGES = np.array([
    0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 48, 56, 64, 72, 80, 88, 96,
    108, 120, 132, 144, 160, 176, 196, 216, 240, 264, 292, 320, 352, 384,
    416, 448, 480, 512, 544, 576, 608, 640, 672, 704, 736, 768, 800, 832,
    864, 896, 928, 1024,
])

NUM_BANDS = len(BAND_EDGES) - 1          # 49
BAND_LO = BAND_EDGES[:-1]                # first bin of each band
BAND_HI = BAND_EDGES[1:]                 # one past the last bin
BAND_WIDTH = BAND_HI - BAND_LO           # bins per band

# Width of one bin in Hz: FS / (2 * M) = 23.4375 Hz.
BIN_HZ = FS / (2 * NUM_COEFFS)

# Band index of every bin, shape (1024,).
BIN_TO_BAND = np.repeat(np.arange(NUM_BANDS), BAND_WIDTH)


def hz_to_bark(f_hz):
    """Change frequency in Hz to Bark (Zwicker and Terhardt formula)."""
    f = np.asarray(f_hz, dtype=np.float64)
    return 13.0 * np.arctan(0.00076 * f) + 3.5 * np.arctan((f / 7500.0) ** 2)


# Lower edge, upper edge and center of each band in Hz.
BAND_LO_HZ = BAND_LO * BIN_HZ
BAND_HI_HZ = BAND_HI * BIN_HZ
BAND_CENTER_HZ = 0.5 * (BAND_LO_HZ + BAND_HI_HZ)
BAND_CENTER_BARK = hz_to_bark(BAND_CENTER_HZ)


def band_sum(values):
    """Sum over the bins of each band. Shape (..., 1024) -> (..., 49)."""
    return np.add.reduceat(values, BAND_LO, axis=-1)


def band_min(values):
    """Smallest value in each band. Shape (..., 1024) -> (..., 49)."""
    return np.minimum.reduceat(values, BAND_LO, axis=-1)


def band_max(values):
    """Largest value in each band. Shape (..., 1024) -> (..., 49)."""
    return np.maximum.reduceat(values, BAND_LO, axis=-1)
