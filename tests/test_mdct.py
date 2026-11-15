"""Tests for src/codec/mdct.py."""

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from codec import mdct
from codec.constants import FRAME_LEN, HOP, NUM_COEFFS

ROOT = Path(__file__).resolve().parent.parent
AUDIO_IN = ROOT / "audio_in"
AUDIO_FILES = ["speech.wav", "harpsichord.wav", "castanets.wav"]

LENGTHS = [1, 2, 100, 1023, 1024, 1025, 2048, 12345, 480000]
MAX_ERROR = 1e-10


def random_signal(length, seed=0):
    rng = np.random.default_rng(seed + length)
    return rng.uniform(-1.0, 1.0, length)


def test_window_follows_princen_bradley():
    w = mdct.WINDOW
    assert len(w) == FRAME_LEN
    assert np.allclose(w[:HOP] ** 2 + w[HOP:] ** 2, 1.0, atol=1e-15)
    assert np.allclose(w, w[::-1])  # symmetric


@pytest.mark.parametrize("length", LENGTHS)
def test_shapes(length):
    x = random_signal(length)
    coeffs = mdct.mdct_analysis(x)
    assert coeffs.shape == (mdct.num_frames(length), NUM_COEFFS)
    assert mdct.frame_signal(x).shape == (mdct.num_frames(length), FRAME_LEN)


def test_fast_mdct_matches_direct_formula():
    frames = mdct.frame_signal(random_signal(20000, seed=1))
    fast = mdct.mdct_frames(frames)
    slow = mdct.mdct_direct(frames)
    assert np.max(np.abs(fast - slow)) < 1e-9 * np.max(np.abs(slow))


def test_fast_imdct_matches_direct_formula():
    coeffs = np.random.default_rng(2).normal(size=(8, NUM_COEFFS))
    fast = mdct.imdct_frames(coeffs)
    slow = mdct.imdct_direct(coeffs)
    assert np.max(np.abs(fast - slow)) < 1e-12


@pytest.mark.parametrize("length", LENGTHS)
def test_perfect_reconstruction_random(length):
    x = random_signal(length)
    y = mdct.mdct_synthesis(mdct.mdct_analysis(x), length)
    assert len(y) == length
    assert np.max(np.abs(x - y)) < MAX_ERROR


@pytest.mark.parametrize("name", AUDIO_FILES)
def test_perfect_reconstruction_audio(name):
    path = AUDIO_IN / name
    if not path.exists():
        pytest.skip(f"{path} not found; run scripts/prepare_audio.py")
    x, _ = sf.read(str(path), dtype="float64")
    y = mdct.mdct_synthesis(mdct.mdct_analysis(x), len(x))
    assert len(y) == len(x)
    assert np.max(np.abs(x - y)) < MAX_ERROR


@pytest.mark.parametrize("length", [1, 1024, 1025, 12345])
@pytest.mark.parametrize("where", ["start", "middle", "end"])
def test_unit_impulse(length, where):
    pos = {"start": 0, "middle": length // 2, "end": length - 1}[where]
    x = np.zeros(length)
    x[pos] = 1.0
    y = mdct.mdct_synthesis(mdct.mdct_analysis(x), length)
    assert len(y) == length
    assert np.max(np.abs(x - y)) < MAX_ERROR


def test_wrong_frame_count_is_an_error():
    coeffs = mdct.mdct_analysis(random_signal(5000))
    with pytest.raises(ValueError):
        mdct.mdct_synthesis(coeffs, 9000)
