"""Tests for src/codec/pam_baseline.py."""

import numpy as np

from codec import pam_baseline as pam
from codec.bands import NUM_BANDS
from codec.constants import FRAME_LEN, FS, NUM_COEFFS


def sine_frame(freq_hz, amplitude):
    t = np.arange(FRAME_LEN) / FS
    return amplitude * np.sin(2 * np.pi * freq_hz * t)


def test_output_shapes():
    r = pam.analyze(sine_frame(1000.0, 0.5))
    for arr in (r.freqs_hz, r.spectrum_db, r.ath_db, r.threshold_db):
        assert arr.shape == (NUM_COEFFS,)
    assert r.smr_db.shape == (NUM_BANDS,)
    assert np.all(np.isfinite(r.smr_db))


def test_full_scale_sine_is_96_db():
    # A sine exactly at a bin center, amplitude 1.0 -> 96 dB SPL at that bin.
    k = 64
    r = pam.analyze(sine_frame(k * FS / FRAME_LEN, 1.0))
    assert abs(r.spectrum_db[k] - 96.0) < 0.01


def test_1khz_sine_masking_peak_near_1khz():
    r = pam.analyze(sine_frame(1000.0, 0.5))
    excess = r.threshold_db - r.ath_db           # the part made by masking
    peak_hz = r.freqs_hz[np.argmax(excess)]
    assert abs(peak_hz - 1000.0) <= 50.0
    # Inside 100 Hz .. 15 kHz the global curve is highest near 1 kHz.
    mid = (r.freqs_hz > 100) & (r.freqs_hz < 15000)
    peak_mid_hz = r.freqs_hz[mid][np.argmax(r.threshold_db[mid])]
    assert abs(peak_mid_hz - 1000.0) <= 50.0
    # Near the tone, the masking curve stays below the tone itself.
    assert r.threshold_db[mid].max() < r.spectrum_db.max()


def test_1khz_masker_is_found():
    r = pam.analyze(sine_frame(1000.0, 0.5))
    assert np.any(np.abs(r.freqs_hz[r.masker_bins] - 1000.0) <= 50.0)


def test_silent_frame_is_only_ath():
    r = pam.analyze(np.zeros(FRAME_LEN))
    assert len(r.masker_bins) == 0
    assert np.allclose(r.threshold_db, r.ath_db, atol=1e-9)


def test_ath_shape():
    ath = pam.ath_db(np.array([20.0, 1000.0, 3300.0, 16000.0]))
    assert ath[2] < ath[1] < ath[0]     # ear is most sensitive near 3-4 kHz
    assert ath[3] > ath[1]
    assert pam.ath_db(0.0) == pam.ath_db(pam.ATH_MIN_FREQ_HZ)  # clamped
    assert np.all(np.isfinite(pam.ATH_DB))


def test_spreading_function_peak_is_zero_db():
    dz = np.linspace(-5, 5, 10001)
    sf = pam.schroeder_spreading_db(dz)
    assert abs(sf.max()) < 0.01
    assert abs(dz[np.argmax(sf)]) < 0.01
    assert pam.schroeder_spreading_db(-2.0) < pam.schroeder_spreading_db(2.0)
