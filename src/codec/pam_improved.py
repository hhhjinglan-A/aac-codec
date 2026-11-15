"""Improved psychoacoustic model (PAM).

This model is the SAME as the baseline, except for the maskers.
The FFT, the dB SPL calibration, the ATH, the Schroeder spreading function,
the global sum and the SMR all use the baseline functions.

Maskers, in the style of MPEG-1 psychoacoustic Model 1:

1. Tonal maskers. A local peak at bin k is "tonal" if it is at least 7 dB
   higher than every bin at distance 2 .. dk (on both sides).
   dk depends on frequency. Model 1 (Layer II) uses a 1024-point FFT with
   46.875 Hz bins and checks these distances:
       below 3 kHz   2 bins       = up to  94 Hz
       3 - 6 kHz     2 .. 3 bins  = up to 141 Hz
       6 - 12 kHz    2 .. 6 bins  = up to 281 Hz
       above 12 kHz  2 .. 12 bins = up to 563 Hz
   Our FFT has 2048 points and 23.4375 Hz bins, so we keep the same
   distances in Hz: dk = 4, 6, 12, 24 bins. We still start at distance 2,
   because bins k-1 and k+1 are inside the main lobe of the Hann window
   (the main lobe is +-2 bins wide for any FFT length).
   Tonal masker level = power of bins k-1, k, k+1 added together
   (the main lobe holds the power of the tone).
   Offset = -6.025 - 0.275 z dB.

2. Noise maskers. We remove the tonal peaks and their +-dk neighbours.
   In each critical band (1 Bark wide) we add up the power that is left
   and make ONE noise masker at the geometric-mean bin of the band.
   Offset = -2.025 - 0.175 z dB (same as the baseline).

3. Like the baseline, we keep only maskers that are above the ATH.

Why: the baseline treats every peak as noise. A tone masks much less than
noise of the same level, so the baseline puts the masking curve too high
near tones. The baseline also adds up every small peak in a noisy region.
"""

import numpy as np

from .constants import FRAME_LEN, FS, NUM_COEFFS
from .pam_baseline import (
    ATH_DB,
    BARK,
    FREQS_HZ,
    PamResult,
    band_smr_db,
    db_to_power,
    global_threshold_db,
    noise_masker_offset_db,
    power_spectrum_db,
    power_to_db,
    spread_maskers_db,
)

MODEL_NAME = "improved"
MODEL_ID = 1

TONAL_MARGIN_DB = 7.0

# ---- Tonal neighbourhood (distance in bins, depends on frequency) ----------
FFT_BIN_HZ = FS / FRAME_LEN                          # 23.4375 Hz
NEIGHBOR_EDGES_HZ = np.array([3000.0, 6000.0, 12000.0])
NEIGHBOR_MAX_HZ = np.array([93.75, 140.625, 281.25, 562.5])   # Model 1 distances
NEIGHBOR_MIN_BINS = 2
NEIGHBOR_MAX_BINS = np.rint(NEIGHBOR_MAX_HZ / FFT_BIN_HZ).astype(int)   # 4, 6, 12, 24
DK = NEIGHBOR_MAX_BINS[np.searchsorted(NEIGHBOR_EDGES_HZ, FREQS_HZ, side="right")]

# ---- Critical bands for noise maskers (1 Bark each) -------------------------
CRITICAL_BAND = np.floor(BARK).astype(int)           # band number of each bin
NUM_CRITICAL_BANDS = int(CRITICAL_BAND.max()) + 1    # 25


def _geometric_mean_bins():
    """Geometric-mean bin of each critical band (bin 0 is left out: log(0))."""
    k = np.arange(NUM_COEFFS)
    out = np.zeros(NUM_CRITICAL_BANDS, dtype=int)
    for c in range(NUM_CRITICAL_BANDS):
        members = k[(CRITICAL_BAND == c) & (k > 0)]
        out[c] = int(np.rint(np.exp(np.mean(np.log(members)))))
    return out


GEO_MEAN_BIN = _geometric_mean_bins()


def tonal_offset_db(z):
    """MPEG-1 Model 1 offset for a tonal masker at z Bark."""
    return -6.025 - 0.275 * np.asarray(z)


def find_tonal_peaks(spectrum_db):
    """Bins of tonal peaks (before the ATH check). Returns bin indexes."""
    p = spectrum_db
    k = np.arange(1, NUM_COEFFS - 1)
    tonal = (p[k] > p[k - 1]) & (p[k] >= p[k + 1])
    for j in range(NEIGHBOR_MIN_BINS, NEIGHBOR_MAX_BINS.max() + 1):
        in_hood = j <= DK[k]
        for nb in (k - j, k + j):
            inside = (nb >= 0) & (nb < NUM_COEFFS)
            diff = p[k] - p[np.clip(nb, 0, NUM_COEFFS - 1)]
            ok = ~(in_hood & inside) | (diff >= TONAL_MARGIN_DB)
            tonal &= ok
    return k[tonal]


def find_maskers(spectrum_db):
    """Steps 1-3. Returns (bins, levels_db, is_tonal), all shape (K,)."""
    power = db_to_power(spectrum_db)

    # 1. Tonal maskers: power of the main lobe (k-1, k, k+1).
    tonal_bins = find_tonal_peaks(spectrum_db)
    tonal_db = power_to_db(power[tonal_bins - 1] + power[tonal_bins] + power[tonal_bins + 1])

    # 2. Noise maskers: remove tonal peaks and their neighbours, then add up
    #    what is left in each critical band.
    left = power.copy()
    for k in tonal_bins:
        left[max(0, k - DK[k]):k + DK[k] + 1] = 0.0
    noise_power = np.bincount(CRITICAL_BAND, weights=left, minlength=NUM_CRITICAL_BANDS)
    has_noise = noise_power > 0
    noise_bins = GEO_MEAN_BIN[has_noise]
    noise_db = power_to_db(noise_power[has_noise])

    bins = np.concatenate([tonal_bins, noise_bins])
    levels = np.concatenate([tonal_db, noise_db])
    is_tonal = np.concatenate([np.ones(len(tonal_bins), bool), np.zeros(len(noise_bins), bool)])

    # 3. Keep only maskers above the ATH (same rule as the baseline).
    keep = levels > ATH_DB[bins]
    return bins[keep], levels[keep], is_tonal[keep]


def analyze(frame):
    """Run the improved PAM on one 2048-sample frame. Returns PamResult."""
    frame = np.asarray(frame, dtype=np.float64)
    if frame.shape != (FRAME_LEN,):
        raise ValueError(f"frame must have shape ({FRAME_LEN},)")
    spectrum = power_spectrum_db(frame)
    bins, levels, is_tonal = find_maskers(spectrum)
    z = BARK[bins]
    offsets = np.where(is_tonal, tonal_offset_db(z), noise_masker_offset_db(z))
    threshold = global_threshold_db(spread_maskers_db(bins, levels, offsets), ATH_DB)
    return PamResult(
        freqs_hz=FREQS_HZ,
        spectrum_db=spectrum,
        ath_db=ATH_DB,
        threshold_db=threshold,
        masker_bins=bins,
        smr_db=band_smr_db(spectrum, threshold),
        masker_db=levels,
        masker_tonal=is_tonal,
    )
