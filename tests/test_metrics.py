"""Tests for scripts/metrics.py."""

import numpy as np
import pytest

import metrics

RNG = np.random.default_rng(0)
X = 0.3 * RNG.normal(size=48000).clip(-3, 3) / 3


def test_snr_known_value():
    noise = RNG.normal(size=X.size)
    noise *= np.sqrt(np.sum(X ** 2) / np.sum(noise ** 2)) / 10 ** (20 / 20)   # 20 dB below
    assert abs(metrics.snr_db(X, X + noise) - 20.0) < 1e-9


def test_identical_signals():
    assert metrics.log_spectral_distance_db(X, X) == 0.0
    assert metrics.segmental_snr_db(X, X) == metrics.SEG_MAX_DB
    assert metrics.level_change_db(X, X) == 0.0
    assert metrics.find_lag(X, X) == 0


def test_estimated_gain():
    assert abs(metrics.estimated_gain_db(X, X)) < 1e-12
    assert abs(metrics.estimated_gain_db(X, 10 ** (3 / 20) * X) - 3.0) < 1e-9
    # Removing part of the signal (like a band set to zero) is not a gain.
    spec = np.fft.rfft(X)
    spec[len(spec) // 2:] = 0
    lowpassed = np.fft.irfft(spec, n=X.size)
    assert abs(metrics.estimated_gain_db(X, lowpassed)) < 1e-9
    assert metrics.level_change_db(X, lowpassed) < -2.0


def test_lsd_floor_is_16_bit_noise():
    assert -32.0 < metrics.LSD_FLOOR_DB < -29.0


def test_align_removes_delay_without_changing_level():
    for delay in (0, 1, 312, 1024, 2111):
        delayed = np.concatenate([np.zeros(delay), 0.8 * X, np.zeros(500)])
        out, lag, padded = metrics.align(X, delayed)
        assert lag == delay
        assert len(out) == len(X)
        assert np.allclose(out, 0.8 * X)


def test_align_negative_delay():
    early = X[100:]
    out, lag, padded = metrics.align(X, early)
    assert lag == -100
    assert padded == 0 and len(out) == len(X)
    assert np.allclose(out[100:], X[100:])


def test_lsd_band_option():
    noisy = X + 0.01 * RNG.normal(size=X.size)
    full = metrics.log_spectral_distance_db(X, noisy)
    assert metrics.log_spectral_distance_db(X, noisy, band_hz=(0, 24001)) == pytest.approx(full)
    assert metrics.log_spectral_distance_db(X, X, band_hz=(10000, 16000)) == 0.0
    # Remove everything above 8 kHz: only the high region gets worse.
    spec = np.fft.rfft(X)
    spec[np.fft.rfftfreq(X.size, 1 / 48000) >= 8000] = 0
    low = np.fft.irfft(spec, n=X.size)
    assert metrics.log_spectral_distance_db(X, low, band_hz=(0, 7000)) < 1.0
    assert metrics.log_spectral_distance_db(X, low, band_hz=(10000, 16000)) > 20.0


def test_segment_snrs_match_segmental_snr():
    noisy = X + 0.03 * RNG.normal(size=X.size)
    snrs, rms = metrics.segment_snrs_db(X, noisy)
    assert snrs.shape == rms.shape == (X.size // metrics.SEG_LEN,)
    assert np.mean(snrs) == pytest.approx(metrics.segmental_snr_db(X, noisy))
