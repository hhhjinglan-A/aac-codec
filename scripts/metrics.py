"""Quality measures and output checks (used by run_all.py).

All functions take two float signals in [-1, 1] with the same length:
ref = original, test = decoded. They are NOT part of the codec.
"""

import sys
from pathlib import Path

import numpy as np
from scipy.signal import correlate, correlation_lags

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from codec import mdct  # noqa: E402
from codec.bands import BAND_HI_HZ, band_sum  # noqa: E402
from codec.constants import FRAME_LEN, FS, NUM_COEFFS  # noqa: E402
from codec.pam_baseline import HANN, SPL_OFFSET_DB  # noqa: E402

# Segmental SNR: 1024-sample segments (21.3 ms), each SNR limited to
# [-10, 35] dB (common practice), silent segments left out.
SEG_LEN = 1024
SEG_MIN_DB, SEG_MAX_DB = -10.0, 35.0
SILENCE_RMS = 1e-4            # -80 dBFS: quieter segments/frames are "silent"

# Log-spectral distance: same 2048-point Hann frames and dB SPL scale as the
# PAM. Levels below the noise of 16-bit audio (about -30 dB SPL per bin)
# carry no information, so both spectra are floored there.
LSD_FLOOR_DB = SPL_OFFSET_DB + 10 * np.log10(np.sum(HANN ** 2) * (1 / 32768) ** 2 / 12)

MAX_LAG = 4096                # search range for the delay, in samples
FFT_FREQS_HZ = np.arange(NUM_COEFFS) * FS / FRAME_LEN    # centre of each LSD bin


def snr_db(ref, test):
    """Full-band SNR in dB."""
    return float(10 * np.log10(np.sum(ref ** 2) / np.sum((ref - test) ** 2)))


def segment_snrs_db(ref, test):
    """SNR of each 1024-sample segment with sound, limited to [-10, 35] dB.

    Returns (snr_db, ref_rms), both shape (segments with sound,).
    """
    n = len(ref) // SEG_LEN * SEG_LEN
    r = ref[:n].reshape(-1, SEG_LEN)
    e = (ref[:n] - test[:n]).reshape(-1, SEG_LEN)
    rms = np.sqrt(np.mean(r ** 2, axis=1))
    sound = rms >= SILENCE_RMS
    sig = np.sum(r[sound] ** 2, axis=1)
    err = np.maximum(np.sum(e[sound] ** 2, axis=1), 1e-30)
    return np.clip(10 * np.log10(sig / err), SEG_MIN_DB, SEG_MAX_DB), rms[sound]


def segmental_snr_db(ref, test):
    """Mean of per-segment SNR (dB), each limited to [-10, 35] dB."""
    return float(np.mean(segment_snrs_db(ref, test)[0]))


def _levels_db(x):
    """Hann spectra of the codec frames in dB SPL, shape (frames, 1024)."""
    frames = mdct.frame_signal(x)
    spec = np.fft.rfft(frames * HANN, axis=1)[:, :NUM_COEFFS]
    level = SPL_OFFSET_DB + 10 * np.log10(np.maximum(np.abs(spec) ** 2, 1e-300))
    return np.maximum(level, LSD_FLOOR_DB), frames


def log_spectral_distance_db(ref, test, band_hz=None):
    """Mean log-spectral distance (dB) over frames with sound.

    band_hz = (low, high) uses only the FFT bins with low <= f < high.
    None (default) uses all bins, 0 - 24 kHz.
    """
    lr, frames = _levels_db(ref)
    lt, _ = _levels_db(test)
    sound = np.sqrt(np.mean(frames ** 2, axis=1)) >= SILENCE_RMS
    bins = slice(None) if band_hz is None else \
        (FFT_FREQS_HZ >= band_hz[0]) & (FFT_FREQS_HZ < band_hz[1])
    diff = lr[sound][:, bins] - lt[sound][:, bins]
    return float(np.mean(np.sqrt(np.mean(diff ** 2, axis=1))))


def snr_below_db(ref, test, max_hz=16000):
    """SNR (dB) using only bands with top edge <= max_hz (MDCT domain)."""
    keep = BAND_HI_HZ <= max_hz
    a, b = mdct.mdct_analysis(ref), mdct.mdct_analysis(test)
    return float(10 * np.log10(band_sum(a ** 2)[:, keep].sum() / band_sum((a - b) ** 2)[:, keep].sum()))


def find_lag(ref, test, max_lag=MAX_LAG):
    """Delay of test against ref in samples (test[n] ~ ref[n - lag]).

    Found with the peak of the cross-correlation, inside +-max_lag.
    """
    corr = correlate(test, ref, mode="full", method="fft")
    lags = correlation_lags(len(test), len(ref), mode="full")
    inside = np.abs(lags) <= max_lag
    return int(lags[inside][np.argmax(corr[inside])])


def align(ref, test, max_lag=MAX_LAG):
    """Remove the delay of test and cut/pad it to len(ref).

    Returns (aligned, lag, padded) where padded = zeros added at the end.
    Only shifts in time: the level is not changed.
    """
    lag = find_lag(ref, test, max_lag)
    shifted = test[lag:] if lag >= 0 else np.concatenate([np.zeros(-lag), test])
    padded = max(0, len(ref) - len(shifted))
    out = np.concatenate([shifted, np.zeros(padded)])[:len(ref)]
    return out, lag, padded


def level_change_db(ref, test):
    """RMS level of test minus RMS level of ref, in dB.

    At low bit rates this is negative even with no gain at all, because
    the codec sets some coefficients to zero (energy is lost).
    """
    return float(10 * np.log10(np.sum(test ** 2) / np.sum(ref ** 2)))


def estimated_gain_db(ref, test):
    """Gain that the output seems to have, in dB (0 dB = no gain).

    We fit ref ~ test / a, so a = <test, test> / <ref, test>.
    Parts the codec set to zero are in neither sum, and rounding error is
    almost uncorrelated with test, so a stays close to 1 (about +-0.5 dB)
    when no gain was applied. A real gain (e.g. normalization) moves it
    by exactly that gain.
    """
    return float(20 * np.log10(np.dot(test, test) / np.dot(ref, test)))


def full_scale_samples(test):
    """Number of samples at 16-bit full scale (possible clipping)."""
    return int(np.sum(np.abs(np.round(test * 32768)) >= 32767))
