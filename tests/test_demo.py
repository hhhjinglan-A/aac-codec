"""Tests for the demo data (make_demo.py), the submission folder
(make_submission.py) and the one-command script (reproduce.py).

No real audio is needed: small files are made here.
"""

import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

import make_demo
import make_submission
import reproduce
from codec.allocation import frame_bits
from codec.bands import NUM_BANDS
from codec.constants import FS, NUM_COEFFS
from encode import encode_signal


# ---- make_demo.py ----------------------------------------------------------------

def test_freq_groups_cover_every_bin_once():
    lo, hi = make_demo.freq_groups()
    assert lo[0] == 1 and hi[-1] == NUM_COEFFS
    assert np.array_equal(lo[1:], hi[:-1])          # no gap, no overlap
    assert np.all(hi > lo)
    assert 120 < len(lo) < 250
    f = make_demo.group_freqs_hz(lo, hi)
    assert np.all(np.diff(f) > 0)


def test_group_values():
    lo, hi = make_demo.freq_groups()
    db = np.full((3, NUM_COEFFS), 40.0)
    db[:, 500] = 70.0
    mx = make_demo.group_max_db(db, lo)
    mean = make_demo.group_mean_db(db, lo)
    assert mx.shape == mean.shape == (3, len(lo))
    g = np.searchsorted(lo, 500, side="right") - 1
    assert mx[0, g] == 70.0                           # the peak is kept
    assert 40.0 < mean[0, g] < 70.0                   # the mean is between
    assert np.allclose(np.delete(mean[0], g), 40.0)


def test_db_bytes_round_trip():
    db = np.array([-20.0, -3.3, 0.0, 47.26, 107.5])
    back = make_demo.bytes_to_db(make_demo.db_to_bytes(db))
    assert np.max(np.abs(back - db)) <= make_demo.DB_STEP / 2
    assert make_demo.db_to_bytes([-100.0, 200.0]).tolist() == [0, 255]   # clipped


def test_read_allocation(tmp_path):
    rng = np.random.default_rng(1)
    x = 0.1 * rng.standard_normal(FS // 2)
    path = tmp_path / "x.bin"
    path.write_bytes(encode_signal(x, 64, "improved"))
    bits, header = make_demo.read_allocation(path)
    assert bits.shape == (header.num_frames, NUM_BANDS)
    assert header.model_id == 1
    assert set(np.unique(bits)) <= {0, *range(2, 16)}
    # Frame sizes add up to the file size (header 160 bits, padding < 8 bits).
    total = 160 + sum(frame_bits(b) for b in bits)
    assert path.stat().st_size * 8 - total < 8


def test_audio_entries(tmp_path):
    (tmp_path / "audio_in").mkdir()
    (tmp_path / "out").mkdir()
    sf.write(tmp_path / "audio_in" / "speech.wav", np.zeros(480), FS, subtype="PCM_16")
    rows = []
    for model in ("baseline", "improved", "aac"):
        for kbps in make_demo.RATES:
            if model == "aac" and kbps not in (64, 96):
                continue
            wav = f"out/speech_{model}_{kbps}k.wav"
            sf.write(tmp_path / wav, np.full(480, 0.25), FS, subtype="PCM_16")
            rows.append({"source": "speech", "model": model, "target_kbps": kbps, "test_wav": wav})
    out = make_demo.audio_entries("speech", rows, root=tmp_path)
    assert set(out) == {"speech_original"} | {f"speech_{k}k" for k in make_demo.RATES}
    assert set(out["speech_64k"]) == {"baseline", "improved", "aac"}
    assert set(out["speech_32k"]) == {"baseline", "improved"}
    x = make_demo.make_abx.base64_to_pcm16(out["speech_32k"]["baseline"])
    assert len(x) == 480 and np.all(x == 8192)


def test_write_js(tmp_path):
    path = tmp_path / "a.js"
    make_demo.write_js(path, "DEMO_DATA", "speech", {"n": 3})
    text = path.read_text()
    assert 'window.DEMO_DATA["speech"] = ' in text
    assert json.loads(text.split(" = ", 2)[-1].rstrip().rstrip(";")) == {"n": 3}


# ---- make_submission.py -----------------------------------------------------------

def test_submission_audio_folder(tmp_path):
    root, out = tmp_path / "proj", tmp_path / "sub"
    (root / "audio_in").mkdir(parents=True)
    (root / "out").mkdir()
    sf.write(root / "audio_in" / "speech.wav", np.zeros(48), FS, subtype="PCM_16")
    rows = []
    for model, kind in (("baseline", "mine"), ("aac", "anchor")):
        enc = f"out/speech_{model}_64k.{'bin' if kind == 'mine' else 'm4a'}"
        wav = f"out/speech_{model}_64k.wav"
        (root / enc).write_bytes(b"x")
        (root / wav).write_bytes(b"y")
        rows.append({"source": "speech", "model": model, "kind": kind, "target_kbps": 64,
                     "actual_kbps": 64.0, "file_bytes": 1, "encoded_file": enc, "test_wav": wav,
                     "visqol_mos": 4.0})
    n = make_submission.audio_folder(rows, out, root=root)
    assert n == 5
    assert (out / "baseline" / "speech_baseline_64k.bin").exists()
    assert (out / "anchors" / "speech_aac_64k.m4a").exists()
    assert (out / "input" / "speech.wav").exists()
    table = (out / "README.md").read_text()
    assert "| speech | my codec, baseline PAM | 64 | 64.00 | 1 | 4.000 |" in table


def test_submission_masking_figures_exist():
    for name in make_submission.MASKING_FIGURES:
        assert (make_submission.ROOT / "figures" / name).exists(), name


# ---- reproduce.py -------------------------------------------------------------------

def test_reproduce_steps():
    names = reproduce.STEP_NAMES
    assert len(names) == len(set(names))
    # ViSQOL needs the outputs of run_all, and add_visqol needs ViSQOL.
    assert names.index("run_all") < names.index("visqol") < names.index("add_visqol")
    assert names.index("demo") < names.index("submission")
    for _, cmd, _ in reproduce.STEPS:
        if cmd and cmd[1].endswith(".py"):
            assert Path(cmd[1]).exists(), cmd[1]      # every script that a step runs is there


def test_reproduce_bad_step_name():
    with pytest.raises(SystemExit):
        reproduce.main(["--from", "nothing"])
