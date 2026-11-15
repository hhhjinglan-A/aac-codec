"""Tests for src/codec/pam_improved.py."""

import numpy as np

from codec import pam_baseline as pb
from codec import pam_improved as pi
from codec.bands import NUM_BANDS
from codec.constants import FRAME_LEN, FS, NUM_COEFFS

T = np.arange(FRAME_LEN) / FS


def sine(freq_hz, amplitude=0.5, phase=0.0):
    return amplitude * np.sin(2 * np.pi * freq_hz * T + phase)


def test_same_interface_as_baseline():
    r = pi.analyze(sine(1000.0))
    assert type(r) is pb.PamResult
    assert r.smr_db.shape == (NUM_BANDS,)
    assert r.threshold_db.shape == (NUM_COEFFS,)
    assert len(r.masker_bins) == len(r.masker_db) == len(r.masker_tonal)
    assert pi.MODEL_ID != pb.MODEL_ID


def test_same_spectrum_and_ath_as_baseline():
    frame = sine(1000.0) + 0.01 * np.random.default_rng(0).normal(size=FRAME_LEN)
    a, b = pb.analyze(frame), pi.analyze(frame)
    assert np.array_equal(a.spectrum_db, b.spectrum_db)
    assert np.array_equal(a.ath_db, b.ath_db)


def test_neighbourhood_depends_on_frequency():
    hz = np.array([1000.0, 4000.0, 8000.0, 16000.0])
    bins = np.rint(hz / pi.FFT_BIN_HZ).astype(int)
    assert list(pi.DK[bins]) == [4, 6, 12, 24]


def test_critical_bands():
    assert pi.NUM_CRITICAL_BANDS == 25
    for c, k in enumerate(pi.GEO_MEAN_BIN):
        assert pi.CRITICAL_BAND[k] == c          # the masker bin is inside its band


def test_pure_tone_is_one_tonal_masker():
    r = pi.analyze(sine(1000.0))
    tonal_hz = r.freqs_hz[r.masker_bins[r.masker_tonal]]
    assert len(tonal_hz) == 1
    assert abs(tonal_hz[0] - 1000.0) <= 2 * pi.FFT_BIN_HZ


def test_harmonic_tone_all_partials_tonal():
    x = sum(0.3 * 10 ** (-3 * h / 20) * np.sin(2 * np.pi * 220 * (h + 1) * T + h) for h in range(20))
    r = pi.analyze(x)
    assert r.masker_tonal.sum() == 20


def test_tone_masks_less_than_in_baseline():
    # The tonal offset is about 4-6 dB lower than the noise offset.
    a, b = pb.analyze(sine(1000.0)), pi.analyze(sine(1000.0))
    near = np.abs(a.freqs_hz - 1000.0) < 200
    assert b.threshold_db[near].max() < a.threshold_db[near].max() - 2.0


def test_white_noise_has_few_tonal_maskers():
    x = 0.1 * np.random.default_rng(1).normal(size=FRAME_LEN)
    r = pi.analyze(x)
    assert r.masker_tonal.sum() <= 10
    assert (~r.masker_tonal).sum() <= pi.NUM_CRITICAL_BANDS   # one per critical band


def test_silent_frame_is_only_ath():
    r = pi.analyze(np.zeros(FRAME_LEN))
    assert len(r.masker_bins) == 0
    assert np.allclose(r.threshold_db, r.ath_db, atol=1e-9)


def test_maskers_are_above_ath():
    x = sine(500.0, 0.2) + sine(3000.0, 0.05) + 0.003 * np.random.default_rng(2).normal(size=FRAME_LEN)
    r = pi.analyze(x)
    assert np.all(r.masker_db > r.ath_db[r.masker_bins])
