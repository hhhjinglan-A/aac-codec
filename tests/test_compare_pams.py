"""Tests for the result scripts: compare_pams.py, add_visqol.py, run_all tables.

No audio files are needed: the .bin files here are written by hand.
"""

import math

import numpy as np
import pytest

import add_visqol
import compare_pams as cp
import run_all
from codec.bands import BAND_HI_HZ, BAND_WIDTH, NUM_BANDS
from codec.bitstream import BitWriter, Header, write_frame, write_header
from codec.constants import FS


# ---- Labels and the hypothesis rules -------------------------------------------

def test_label_uses_the_small_limit():
    assert cp.label(0.099, 0.1) == "small"
    assert cp.label(-0.099, 0.1) == "small"
    assert cp.label(0.1, 0.1) == "better"
    assert cp.label(-0.32, 0.1) == "worse"


def test_agreement():
    assert cp.agreement("better", "better") == "agree"
    assert cp.agreement("small", "small") == "agree"
    assert cp.agreement("better", "worse") == "OPPOSITE"
    assert cp.agreement("worse", "better") == "OPPOSITE"
    assert cp.agreement("better", "small") == "differ"
    assert cp.agreement("small", "worse") == "differ"


def make_dv(harp, speech, cast):
    rates = cp.RATES
    return {"harpsichord": dict(zip(rates, harp)), "speech": dict(zip(rates, speech)),
            "castanets": dict(zip(rates, cast))}


def supported(dv):
    return [ok for _, _, _, ok in cp.hypothesis_checks(dv)]


def test_hypothesis_rules_all_supported():
    dv = make_dv(harp=[0.2] * 6, speech=[-0.1, 0.0, 0.05, 0, 0, 0], cast=[0.05, -0.09] + [0] * 4)
    assert supported(dv) == [True, True, True]


def test_hypothesis_rules_edges():
    # Point 2 needs improved > baseline (strictly) at 32, 48 and 64 kb/s.
    dv = make_dv(harp=[0.2, 0.0, 0.2, -1, -1, -1], speech=[0] * 6, cast=[0] * 6)
    assert supported(dv)[0] is False
    # Point 3 needs >= 0 at 2 of the 3 low rates; high rates do not count.
    dv = make_dv(harp=[0] * 6, speech=[-0.01, -0.01, 0.0, 1, 1, 1], cast=[0] * 6)
    assert supported(dv)[1] is False
    # Point 4 needs |difference| < 0.1 at every rate, high rates too.
    dv = make_dv(harp=[0] * 6, speech=[0] * 6, cast=[0, 0, 0, 0, 0, -0.1])
    assert supported(dv)[2] is False


# ---- ViSQOL merge ---------------------------------------------------------------

def test_merge_visqol():
    rows = [{"test_wav": "a.wav"}, {"test_wav": "b.wav"}]
    add_visqol.merge_visqol(rows, {"a.wav": 3.212345, "b.wav": 4.0})
    assert rows[0][run_all.VISQOL_COL] == 3.2123
    assert rows[1][run_all.VISQOL_COL] == 4.0


@pytest.mark.parametrize("scores", [
    {"a.wav": 3.0},                                   # one file missing
    {"a.wav": 3.0, "b.wav": 3.0, "c.wav": 3.0},       # one file too many
    {"a.wav": 3.0, "b.wav": math.nan},                # MATLAB gave NaN
    {"a.wav": 3.0, "b.wav": 0.5},                     # not on the 1 - 5 scale
])
def test_merge_visqol_rejects_bad_input(scores):
    with pytest.raises(ValueError):
        add_visqol.merge_visqol([{"test_wav": "a.wav"}, {"test_wav": "b.wav"}], scores)


def test_read_visqol_empty_cell_is_nan(tmp_path):
    path = tmp_path / "visqol.csv"
    path.write_text("source,test_wav,visqol_mos\nspeech,a.wav,3.5\nspeech,b.wav,\n")
    scores = add_visqol.read_visqol(path)
    assert scores["a.wav"] == 3.5 and math.isnan(scores["b.wav"])


def test_results_csv_round_trip(tmp_path):
    rows = [{"source": "speech", "model": "baseline", "target_kbps": 32, "actual_kbps": 32.0,
             "length_ok": True, "lag_after_align": None, "checks_ok": False,
             "estimated_gain_db": -0.401, "visqol_mos": 3.5, "test_wav": "out/x.wav"}]
    path = tmp_path / "results.csv"
    run_all.write_csv(rows, path)
    assert run_all.read_results(path) == rows


# ---- Bits from a .bin file -----------------------------------------------------

def write_bin(path, allocs):
    """Write a small valid .bin file with the given allocation per frame."""
    writer = BitWriter()
    write_header(writer, Header(sample_rate=FS, num_samples=1024 * (len(allocs) - 1),
                                num_frames=len(allocs), target_kbps=64, model_id=0))
    for bits in allocs:
        bits = np.asarray(bits)
        q = [np.zeros(int(BAND_WIDTH[b]), dtype=np.int64) for b in range(NUM_BANDS)]
        write_frame(writer, bits, np.zeros(NUM_BANDS, dtype=np.int64), q)
    path.write_bytes(writer.to_bytes())


def test_bit_stats(tmp_path):
    low = np.zeros(NUM_BANDS, dtype=int)
    low[0] = 4                                        # only the lowest band
    high = np.zeros(NUM_BANDS, dtype=int)
    high[[0, 40]] = 2                                 # band 40 is above 5 kHz
    silent = np.zeros(NUM_BANDS, dtype=int)
    path = tmp_path / "x.bin"
    write_bin(path, [low, high, silent])
    st = cp.bit_stats(path)
    total = 4 * BAND_WIDTH[0] + 2 * BAND_WIDTH[0] + 2 * BAND_WIDTH[40]
    assert st["high_share"] == pytest.approx(100 * 2 * BAND_WIDTH[40] / total)
    assert st["region_share"][0] == pytest.approx(100 * 6 * BAND_WIDTH[0] / total)
    # Silent frame left out: median of the two top edges.
    assert st["bandwidth"] == pytest.approx((BAND_HI_HZ[0] + BAND_HI_HZ[40]) / 2)
