"""Tests for src/codec/quantize.py."""

import numpy as np
import pytest

from codec import quantize as qz
from codec.bands import BAND_WIDTH, NUM_BANDS
from codec.constants import NUM_COEFFS


def test_scalefactor_table():
    assert len(qz.SF_TABLE) == 64
    steps_db = 20 * np.log10(qz.SF_TABLE[1:] / qz.SF_TABLE[:-1])
    assert np.allclose(steps_db, 1.5)
    assert np.isclose(qz.SF_TABLE[-1], qz.MDCT_MAX_ABS)


@pytest.mark.parametrize("peak", [0.0, 1e-6, 0.03, 1.0, 37.5, 500.0, 1303.0])
def test_scalefactor_covers_peak(peak):
    idx = int(qz.scalefactor_index(peak))
    assert 0 <= idx <= 63
    assert qz.SF_TABLE[idx] >= peak
    if idx > 0:
        assert qz.SF_TABLE[idx - 1] < peak   # smallest one that fits


@pytest.mark.parametrize("bits", qz.ALLOWED_BITS[1:])
def test_levels_and_error(bits):
    sf = 10.0
    x = np.linspace(-sf, sf, 4 * 2 ** bits + 1)  # enough points to hit every level
    q = qz.quantize(x, sf, bits)
    half = 2 ** (bits - 1) - 1
    assert len(np.unique(q)) == 2 ** bits - 1          # 2^b - 1 levels
    assert q.min() == -half and q.max() == half
    assert 0 in q                                        # midtread
    step = qz.step_size(sf, bits)
    err = np.abs(x - qz.dequantize(q, sf, bits))
    assert err.max() <= step / 2 + 1e-12


def test_zero_bits_gives_zeros():
    x = np.array([1.0, -2.0, 3.0])
    assert np.all(qz.quantize(x, 4.0, 0) == 0)
    assert np.all(qz.dequantize(np.zeros(3), 4.0, 0) == 0)


def test_one_bit_is_not_allowed():
    with pytest.raises(ValueError):
        qz.quantize(np.ones(4), 1.0, 1)


def test_frame_round_trip():
    rng = np.random.default_rng(0)
    coeffs = rng.normal(scale=50, size=NUM_COEFFS)
    sf_idx = qz.band_scalefactors(coeffs)
    bits = np.full(NUM_BANDS, 15)
    bits[::5] = 0
    q_bands = qz.quantize_frame(coeffs, bits, sf_idx)
    assert [len(q) for q in q_bands] == [0 if b == 0 else w for b, w in zip(bits, BAND_WIDTH)]
    rebuilt = qz.dequantize_frame(bits, sf_idx, q_bands)
    assert rebuilt.shape == (NUM_COEFFS,)
    step = qz.step_size(qz.SF_TABLE[sf_idx], 15)
    for b in range(NUM_BANDS):
        lo, hi = np.add.accumulate(np.r_[0, BAND_WIDTH])[[b, b + 1]]
        if bits[b] == 0:
            assert np.all(rebuilt[lo:hi] == 0)
        else:
            assert np.max(np.abs(rebuilt[lo:hi] - coeffs[lo:hi])) <= step[b] / 2 + 1e-9
