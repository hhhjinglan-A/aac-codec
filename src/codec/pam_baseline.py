"""Baseline psychoacoustic model (PAM).

A psychoacoustic model guesses how much noise the ear will NOT hear.
Loud sounds hide (mask) quieter sounds at nearby frequencies.

Input: one frame of 2048 samples. It is the SAME frame that the MDCT uses
(from mdct.frame_signal), so the PAM and the MDCT look at the same audio.

Output (see PamResult):
  - the global masking curve for every bin, in dB SPL,
  - the SMR (signal-to-mask ratio) for every band, in dB.

Steps:
  a. Hann window + FFT -> power spectrum in dB SPL.
  b. Absolute threshold of hearing (ATH), Terhardt formula.
  c. Maskers = local peaks of the spectrum that are above the ATH.
  d. Each masker spreads its masking with the Schroeder spreading function
     (in Bark). Baseline: every masker is treated as noise-like, so it gets
     the MPEG-1 Model 1 noise offset: -2.025 - 0.175 * z dB.
  e. Global masking curve = ATH + all masker curves, added as power.
  f. SMR per band = band signal power / allowed noise power, where
     allowed noise = (lowest global threshold in the band) * (band width).

Only the SMR (a ratio) goes to the MDCT side. A ratio does not depend on
the absolute level, so the different scaling of the FFT and the MDCT
does not matter.
"""

from dataclasses import dataclass

import numpy as np
from scipy.signal import get_window

from .bands import BAND_WIDTH, band_min, band_sum, hz_to_bark
from .constants import FRAME_LEN, FS, NUM_COEFFS

MODEL_NAME = "baseline"
MODEL_ID = 0

# ---- Level calibration -----------------------------------------------------
# A full-scale sine (amplitude 1.0) at the center of an FFT bin gives an FFT
# peak of |X| = sum(hann) / 2 = N / 4 = 512. We call this level 96 dB SPL.
#     level_dB_SPL = SPL_OFFSET_DB + 10 * log10(|X|^2)
#     SPL_OFFSET_DB = 96 - 20 * log10(512) = 41.82 dB
# Plots use the same constant, so the y axis is in dB SPL.
FULL_SCALE_SPL_DB = 96.0
HANN = get_window("hann", FRAME_LEN)            # periodic Hann, sum = N / 2
FULL_SCALE_FFT_PEAK = HANN.sum() / 2.0          # 512.0
SPL_OFFSET_DB = FULL_SCALE_SPL_DB - 20.0 * np.log10(FULL_SCALE_FFT_PEAK)

# Lowest level we show for the spectrum (stops log10(0) for silence).
SPECTRUM_FLOOR_DB = -100.0

# ---- Frequency axis --------------------------------------------------------
# We keep FFT bins 0 .. 1023 (we drop the Nyquist bin), so the PAM has the
# same number of bins as the MDCT and can use the same band table.
FREQS_HZ = np.arange(NUM_COEFFS) * FS / FRAME_LEN
BARK = hz_to_bark(FREQS_HZ)

# ---- Absolute threshold of hearing -----------------------------------------
# The Terhardt formula goes to infinity at 0 Hz. We use the 20 Hz value for
# all lower frequencies (20 Hz is the low limit of hearing).
ATH_MIN_FREQ_HZ = 20.0


def ath_db(f_hz):
    """Absolute threshold of hearing in dB SPL (Terhardt)."""
    f = np.maximum(np.asarray(f_hz, dtype=np.float64), ATH_MIN_FREQ_HZ) / 1000.0
    return (3.64 * f ** -0.8
            - 6.5 * np.exp(-0.6 * (f - 3.3) ** 2)
            + 1e-3 * f ** 4)


ATH_DB = ath_db(FREQS_HZ)


@dataclass
class PamResult:
    """Output of a PAM for one frame. Both PAMs return this same type.

    freqs_hz:     (1024,) frequency of each bin in Hz
    spectrum_db:  (1024,) input power spectrum, dB SPL
    ath_db:       (1024,) absolute threshold of hearing, dB SPL
    threshold_db: (1024,) global masking curve, dB SPL
    masker_bins:  (K,)    bin index of each masker
    smr_db:       (49,)   signal-to-mask ratio of each band, dB
    masker_db:    (K,)    level of each masker, dB SPL
    masker_tonal: (K,)    True = tonal masker, False = noise masker
                          (the baseline treats every masker as noise)
    """
    freqs_hz: np.ndarray
    spectrum_db: np.ndarray
    ath_db: np.ndarray
    threshold_db: np.ndarray
    masker_bins: np.ndarray
    smr_db: np.ndarray
    masker_db: np.ndarray
    masker_tonal: np.ndarray


def db_to_power(db):
    return 10.0 ** (np.asarray(db) / 10.0)


def power_to_db(power):
    return 10.0 * np.log10(power)


def power_spectrum_db(frame):
    """Step a: Hann window + FFT. Input (2048,), output (1024,) in dB SPL."""
    spec = np.fft.rfft(np.asarray(frame, dtype=np.float64) * HANN)[:NUM_COEFFS]
    level = SPL_OFFSET_DB + power_to_db(np.maximum(np.abs(spec) ** 2, 1e-300))
    return np.maximum(level, SPECTRUM_FLOOR_DB)


def find_maskers(spectrum_db, ath):
    """Step c: local peaks that are above the ATH. Returns bin indexes."""
    k = np.arange(1, NUM_COEFFS - 1)
    peak = (spectrum_db[k] > spectrum_db[k - 1]) & (spectrum_db[k] >= spectrum_db[k + 1])
    return k[peak & (spectrum_db[k] > ath[k])]


def schroeder_spreading_db(dz):
    """Step d: Schroeder spreading function in dB.

    dz = (Bark of the maskee) - (Bark of the masker). The value is 0 dB at
    dz = 0. It falls fast below the masker and slowly above it.
    """
    d = np.asarray(dz) + 0.474
    return 15.81 + 7.5 * d - 17.5 * np.sqrt(1.0 + d * d)


def noise_masker_offset_db(z):
    """Step d: MPEG-1 Model 1 offset for a noise-like masker at z Bark."""
    return -2.025 - 0.175 * np.asarray(z)


def spread_maskers_db(masker_bins, masker_db, offset_db):
    """Masking curve of each masker: level + offset + spreading function.

    Input: masker_bins (K,), masker_db (K,) levels in dB SPL,
    offset_db (K,) offset of each masker in dB.
    Output: shape (K, 1024), dB SPL. Both PAMs use this function.
    """
    z_m = BARK[np.asarray(masker_bins)][:, None]
    level = np.asarray(masker_db, dtype=np.float64)[:, None]
    offset = np.asarray(offset_db, dtype=np.float64)[:, None]
    return level + offset + schroeder_spreading_db(BARK[None, :] - z_m)


def masker_thresholds_db(spectrum_db, masker_bins):
    """Baseline: every masker is noise-like. Output shape (K, 1024), dB SPL."""
    return spread_maskers_db(masker_bins, spectrum_db[masker_bins],
                             noise_masker_offset_db(BARK[masker_bins]))


def global_threshold_db(per_masker_db, ath):
    """Step e: add the ATH and all masker curves as power."""
    total = db_to_power(ath)
    if len(per_masker_db):
        total = total + db_to_power(per_masker_db).sum(axis=0)
    return power_to_db(total)


def band_smr_db(spectrum_db, threshold_db):
    """Step f: SMR per band in dB.

    signal = sum of signal power in the band
    allowed noise = (lowest threshold power in the band) * (band width)
    """
    signal = band_sum(db_to_power(spectrum_db))
    allowed = band_min(db_to_power(threshold_db)) * BAND_WIDTH
    return power_to_db(signal / allowed)


def analyze(frame):
    """Run the baseline PAM on one 2048-sample frame. Returns PamResult."""
    frame = np.asarray(frame, dtype=np.float64)
    if frame.shape != (FRAME_LEN,):
        raise ValueError(f"frame must have shape ({FRAME_LEN},)")
    spectrum = power_spectrum_db(frame)
    maskers = find_maskers(spectrum, ATH_DB)
    threshold = global_threshold_db(masker_thresholds_db(spectrum, maskers), ATH_DB)
    return PamResult(
        freqs_hz=FREQS_HZ,
        spectrum_db=spectrum,
        ath_db=ATH_DB,
        threshold_db=threshold,
        masker_bins=maskers,
        smr_db=band_smr_db(spectrum, threshold),
        masker_db=spectrum[maskers],
        masker_tonal=np.zeros(len(maskers), dtype=bool),
    )
