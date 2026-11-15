"""Tests for src/codec/bitstream.py."""

import numpy as np
import pytest

from codec import bitstream as bs
from codec.allocation import allocate
from codec.bands import BAND_WIDTH, NUM_BANDS
from codec.constants import NUM_COEFFS
from codec.quantize import quantize_frame


def test_round_trip_single_values():
    items = [(0, 1), (1, 1), (5, 3), (255, 8), (0, 16), (65535, 16),
             (123456789, 32), (2 ** 40 + 7, 41)]
    w = bs.BitWriter()
    for v, n in items:
        w.write(v, n)
    r = bs.BitReader(w.to_bytes())
    assert [r.read(n) for _, n in items] == [v for v, _ in items]


def test_round_trip_random_arrays():
    rng = np.random.default_rng(0)
    plan = [(int(rng.integers(1, 200)), int(rng.integers(1, 17))) for _ in range(300)]
    data = [rng.integers(0, 2 ** n, size=c) for c, n in plan]
    w = bs.BitWriter()
    for d, (_, n) in zip(data, plan):
        w.write_array(d, n)
    total = sum(c * n for c, n in plan)
    assert w.num_bits == total
    out = w.to_bytes()
    assert len(out) == -(-total // 8)          # padded to whole bytes
    r = bs.BitReader(out)
    for d, (c, n) in zip(data, plan):
        assert np.array_equal(r.read_array(c, n), d)
    assert r.bits_left == len(out) * 8 - total < 8


def test_value_too_big_is_an_error():
    with pytest.raises(ValueError):
        bs.BitWriter().write(8, 3)
    with pytest.raises(ValueError):
        bs.BitWriter().write(-1, 3)


def test_reading_past_the_end_is_an_error():
    r = bs.BitReader(b"\x00")
    r.read(8)
    with pytest.raises(EOFError):
        r.read(1)


def test_header_round_trip():
    h = bs.Header(sample_rate=48000, num_samples=480000, num_frames=470,
                  target_kbps=128, model_id=1)
    w = bs.BitWriter()
    bs.write_header(w, h)
    assert w.num_bits == bs.HEADER_BITS == 160
    data = w.to_bytes()
    assert data[:4] == b"JHAC"
    assert bs.read_header(bs.BitReader(data)) == h


def test_bad_magic_is_an_error():
    with pytest.raises(ValueError):
        bs.read_header(bs.BitReader(b"XXXX" + bytes(16)))


def test_frame_round_trip_and_size_matches_allocation():
    rng = np.random.default_rng(1)
    coeffs = rng.normal(scale=30, size=NUM_COEFFS)
    smr = rng.uniform(-5, 25, NUM_BANDS)
    a = allocate(coeffs, smr, 2731)
    q = quantize_frame(coeffs, a.bits, a.sf_idx)

    w = bs.BitWriter()
    bs.write_frame(w, a.bits, a.sf_idx, q)
    assert w.num_bits == a.used_bits          # allocation counts bits correctly

    bits, sf_idx, q2 = bs.read_frame(bs.BitReader(w.to_bytes()))
    assert np.array_equal(bits, a.bits)
    assert np.array_equal(sf_idx, a.sf_idx)
    for b in range(NUM_BANDS):
        assert np.array_equal(q2[b], q[b])
        assert len(q2[b]) == (BAND_WIDTH[b] if bits[b] else 0)
