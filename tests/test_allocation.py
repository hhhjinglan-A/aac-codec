"""Tests for src/codec/allocation.py."""

import numpy as np
import pytest

from codec import allocation as al
from codec.bands import BAND_HI, BAND_LO, NUM_BANDS
from codec.constants import NUM_COEFFS
from codec.quantize import ALLOWED_BITS


def make_frame(seed=0):
    rng = np.random.default_rng(seed)
    coeffs = rng.normal(scale=20.0, size=NUM_COEFFS) * np.linspace(3, 0.1, NUM_COEFFS)
    smr_db = rng.uniform(-10, 20, NUM_BANDS)
    return coeffs, smr_db


@pytest.mark.parametrize("budget", [300, 1365, 2731, 6827])
def test_budget_is_respected(budget):
    coeffs, smr = make_frame()
    a = al.allocate(coeffs, smr, budget)
    assert a.used_bits <= budget
    assert a.used_bits == al.frame_bits(a.bits)
    assert set(np.unique(a.bits)) <= set(ALLOWED_BITS)
    assert np.all(a.sf_idx[a.bits == 0] == 0)


def test_leftover_is_small():
    # The greedy loop only stops when no step fits, so little is left over.
    coeffs, smr = make_frame()
    a = al.allocate(coeffs, smr, 2731)
    assert 2731 - a.used_bits < 4 + 6 + 4   # less than the cheapest first step


def test_more_bits_lower_worst_nmr():
    coeffs, smr = make_frame(1)
    worst = [al.allocate(coeffs, smr, b).nmr_db.max() for b in (800, 1600, 3200, 6400)]
    assert all(w2 <= w1 for w1, w2 in zip(worst, worst[1:]))


def test_zero_band_gets_no_bits():
    coeffs, smr = make_frame(2)
    coeffs[BAND_LO[10]:BAND_HI[10]] = 0.0
    a = al.allocate(coeffs, smr, 100000)
    assert a.bits[10] == 0
    assert np.isneginf(a.nmr_db[10])


def test_huge_budget_fills_all_bands():
    coeffs, smr = make_frame(3)
    a = al.allocate(coeffs, smr, 10 ** 6)
    assert np.all(a.bits == 15)


def test_tiny_budget_gives_no_bits():
    coeffs, smr = make_frame(4)
    a = al.allocate(coeffs, smr, al.FIXED_FRAME_BITS + 5)
    assert np.all(a.bits == 0)
    assert a.used_bits == al.FIXED_FRAME_BITS


def test_highest_nmr_band_gets_bits_first():
    coeffs, _ = make_frame(5)
    smr = np.full(NUM_BANDS, -30.0)
    smr[20] = 40.0                       # band 20 needs much more than the rest
    a = al.allocate(coeffs, smr, al.FIXED_FRAME_BITS + 200)
    assert a.bits[20] > 0
    assert a.bits[20] == a.bits.max()


def test_reservoir_carries_unused_bits():
    r = al.BitReservoir(64, 480000, np.zeros(470, bool), 160)
    first = r.budget(0)
    r.spend(0, first - 100)              # 100 bits not used
    assert r.budget(1) >= first + 100 - 1
    with pytest.raises(ValueError):
        al.BitReservoir(4, 480000, np.zeros(470, bool), 160)   # far too low


def test_reservoir_total_never_over_target():
    rng = np.random.default_rng(0)
    r = al.BitReservoir(96, 480000, np.zeros(470, bool), 160)
    total = 0
    for t in range(470):
        used = int(r.budget(t) - rng.integers(0, 30))
        r.spend(t, used)
        total += used
    assert total <= 96000 * 10 - 160


def test_silent_frames_give_their_share_to_sound_frames():
    silent = np.zeros(470, bool)
    silent[:20] = True
    silent[-30:] = True                  # silence at the end too
    r = al.BitReservoir(64, 480000, silent, 160)
    total = 0
    for t in range(470):
        used = r.budget(t)               # every frame uses all it may use
        r.spend(t, used)
        total += used
    assert r.budget(0) == al.FIXED_FRAME_BITS
    target = 64000 * 10 - 160
    assert target - 470 <= total <= target   # nothing is lost at the end
