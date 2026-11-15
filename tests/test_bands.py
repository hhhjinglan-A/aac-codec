"""Tests for src/codec/bands.py."""

import numpy as np

from codec import bands
from codec.constants import NUM_COEFFS


def test_table_shape():
    assert bands.NUM_BANDS == 49
    assert bands.BAND_EDGES[0] == 0
    assert bands.BAND_EDGES[-1] == NUM_COEFFS
    assert np.all(np.diff(bands.BAND_EDGES) > 0)
    assert bands.BAND_WIDTH.sum() == NUM_COEFFS
    assert np.all(bands.BAND_WIDTH % 4 == 0)


def test_bin_to_band():
    assert bands.BIN_TO_BAND.shape == (NUM_COEFFS,)
    for b in range(bands.NUM_BANDS):
        assert np.all(bands.BIN_TO_BAND[bands.BAND_LO[b]:bands.BAND_HI[b]] == b)


def test_centers_and_bark_increase():
    assert np.all(np.diff(bands.BAND_CENTER_HZ) > 0)
    assert np.all(np.diff(bands.BAND_CENTER_BARK) > 0)
    assert bands.BAND_CENTER_HZ[0] == 2 * bands.BIN_HZ  # band 0 = bins 0..3
    assert bands.BAND_HI_HZ[-1] == 24000.0


def test_bark_known_values():
    assert abs(bands.hz_to_bark(0.0)) < 1e-12
    assert 8.0 < bands.hz_to_bark(1000.0) < 9.0      # about 8.5 Bark
    assert 24.0 < bands.hz_to_bark(16000.0) < 25.0


def test_band_helpers():
    x = np.arange(NUM_COEFFS, dtype=float)
    assert np.allclose(bands.band_min(x), bands.BAND_LO)
    assert np.allclose(bands.band_max(x), bands.BAND_HI - 1)
    assert np.isclose(bands.band_sum(np.ones(NUM_COEFFS)).sum(), NUM_COEFFS)
    assert np.allclose(bands.band_sum(np.ones(NUM_COEFFS)), bands.BAND_WIDTH)
