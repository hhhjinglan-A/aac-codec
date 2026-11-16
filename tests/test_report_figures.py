"""Tests for scripts/plot_report_figures.py (the helpers and one quick figure)."""

import numpy as np
import pytest

import plot_report_figures as prf
from codec.constants import FS, HOP
from encode import encode_signal


def test_rebuild_is_exact_for_odd_length():
    rng = np.random.default_rng(3)
    x = rng.uniform(-1, 1, 5 * HOP + 77)          # not a multiple of the hop
    y = prf.rebuild(x)
    assert y.shape == x.shape
    assert np.max(np.abs(x - y)) < 1e-12


def test_block_max_abs():
    err = np.zeros(2 * HOP + 10)
    err[5] = -3e-15
    err[HOP + 1] = 2e-15
    err[-1] = 1e-15
    out = prf.block_max_abs(err)
    assert out.shape == (3,)
    assert np.allclose(out, [3e-15, 2e-15, 1e-15])


def test_stft_db_full_scale_sine_is_0_db():
    k = 100                                         # a bin centre
    t = np.arange(FS) / FS
    x = np.sin(2 * np.pi * k * FS / prf.STFT_N * t)
    db, times, freqs = prf.stft_db(x)
    assert db.shape == (prf.STFT_N // 2 + 1, len(times))
    mid = db[:, len(times) // 2]
    assert int(np.argmax(mid)) == k
    assert mid[k] == pytest.approx(0.0, abs=0.01)
    assert freqs[-1] == FS / 2


def test_hole_stats(tmp_path):
    rng = np.random.default_rng(4)
    x = 0.1 * rng.standard_normal(FS // 2)
    path = tmp_path / "x.bin"
    path.write_bytes(encode_signal(x, 32, "baseline"))
    share, zeros = prf.hole_stats(path)
    assert 0.0 <= share <= 100.0
    assert zeros.ndim == 1 and zeros.min() >= 0


def test_system_diagram_is_written(tmp_path, monkeypatch):
    monkeypatch.setattr(prf, "FIGURES", tmp_path)
    monkeypatch.setattr(prf, "ROOT", tmp_path.parent)
    path = prf.plot_system_diagram("diagram.png")
    assert path.exists() and path.stat().st_size > 10_000
