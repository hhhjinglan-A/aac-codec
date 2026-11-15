"""Tests for the ABX listening test scripts: make_abx.py and abx_summary.py.

No real audio is needed: the WAV files and result files are made here.
"""

import copy

import numpy as np
import pytest
import soundfile as sf

import abx_summary as summ
import make_abx
from codec.constants import FS


# ---- make_abx.py ----------------------------------------------------------------

def fake_rows():
    rows = []
    for source, kbps in make_abx.GROUPS:
        for model in make_abx.MODELS:
            rows.append({"source": source, "model": model, "kind": "mine", "target_kbps": kbps,
                         "test_wav": f"out/{source}_{model}_{kbps}k.wav"})
    # An anchor row with the same source and rate must be ignored.
    rows.append({"source": "speech", "model": "aac", "kind": "anchor", "target_kbps": 32,
                 "test_wav": "out/speech_aac_32k.wav"})
    return rows


def test_find_wavs():
    wavs = make_abx.find_wavs(fake_rows())
    assert len(wavs) == 2 * len(make_abx.GROUPS)
    assert wavs[("speech", 32, "improved")] == "out/speech_improved_32k.wav"


def test_find_wavs_missing_row():
    rows = [r for r in fake_rows() if not (r["source"] == "castanets" and r["model"] == "improved")]
    with pytest.raises(ValueError):
        make_abx.find_wavs(rows)


def test_pcm16_round_trip(tmp_path):
    rng = np.random.default_rng(0)
    x = rng.integers(-32768, 32768, size=4800, dtype=np.int16)
    x[:2] = [-32768, 32767]
    path = tmp_path / "x.wav"
    sf.write(path, x, FS, subtype="PCM_16")
    y = make_abx.read_pcm16(path)
    assert y.dtype == np.int16 and np.array_equal(y, x)
    assert np.array_equal(make_abx.base64_to_pcm16(make_abx.pcm16_to_base64(y)), x)


@pytest.mark.parametrize("rate, channels, subtype", [
    (44100, 1, "PCM_16"),     # wrong sample rate
    (FS, 2, "PCM_16"),        # stereo
    (FS, 1, "PCM_24"),        # 24-bit
])
def test_read_pcm16_rejects_other_formats(tmp_path, rate, channels, subtype):
    path = tmp_path / "bad.wav"
    sf.write(path, np.zeros((480, channels)), rate, subtype=subtype)
    with pytest.raises(ValueError):
        make_abx.read_pcm16(path)


def test_build_data(tmp_path):
    rows = fake_rows()
    (tmp_path / "out").mkdir()
    for r in rows:
        if r["kind"] == "mine":
            level = 0.1 if r["model"] == "baseline" else 0.2
            sf.write(tmp_path / r["test_wav"], np.full(960, level), FS, subtype="PCM_16")
    data = make_abx.build_data(rows, root=tmp_path)
    assert [g["id"] for g in data["groups"]] == ["speech_32k", "harpsichord_48k", "castanets_48k"]
    g = data["groups"][0]
    assert g["files"]["baseline"]["samples"] == 960
    assert g["files"]["improved"]["rms_dbfs"] - g["files"]["baseline"]["rms_dbfs"] == pytest.approx(6.02, abs=0.01)
    assert len(make_abx.base64_to_pcm16(g["pcm16"]["improved"])) == 960
    assert data["trials_per_group"] == make_abx.TRIALS_PER_GROUP


# ---- abx_summary.py: binomial test ----------------------------------------------

def test_binom_p():
    assert summ.binom_p(10, 10) == pytest.approx(1 / 1024)
    assert summ.binom_p(9, 10) == pytest.approx(11 / 1024)
    assert summ.binom_p(8, 10) == pytest.approx(56 / 1024)
    assert summ.binom_p(0, 10) == pytest.approx(1.0)


def test_min_correct():
    assert summ.min_correct(10, 0.05) == 9
    assert summ.min_correct(10, 0.05 / 3) == 9       # Bonferroni gives the same limit


# ---- abx_summary.py: checking a result file --------------------------------------

def make_session(right_per_group):
    """A result file like abx/index.html writes, with the given right answers per group."""
    n = make_abx.TRIALS_PER_GROUP
    trials, groups, audio = [], [], []
    for block, ((source, kbps), right) in enumerate(zip(make_abx.GROUPS, right_per_group), start=1):
        gid = make_abx.group_id(source, kbps)
        a_model, b_model = ("improved", "baseline") if block % 2 else ("baseline", "improved")
        for t in range(1, n + 1):
            x = "A" if t % 2 else "B"
            answer = x if t <= right else ("B" if x == "A" else "A")
            trials.append({"index": len(trials) + 1, "block": block, "group_id": gid, "source": source,
                           "target_kbps": kbps, "trial_in_group": t, "a_model": a_model, "b_model": b_model,
                           "x": x, "x_model": a_model if x == "A" else b_model, "answer": answer,
                           "correct": answer == x, "note": "听不出" if t == 1 else "",
                           "plays": {"A": 1, "B": 1, "X": 2}})
        groups.append({"id": gid, "source": source, "target_kbps": kbps, "block": block,
                       "a_model": a_model, "b_model": b_model, "n": n, "correct": right})
        audio.append({"id": gid, "source": source, "target_kbps": kbps,
                      "files": {m: {"wav": f"out/{gid}_{m}.wav", "sha256": "0" * 64, "rms_dbfs": -20.0}
                                for m in make_abx.MODELS}})
    return {"format": summ.RESULT_FORMAT, "finished": "2026-11-15T20:00:00Z",
            "design": {"trials_per_group": n, "alpha": 0.05}, "audio": {"groups": audio},
            "groups": groups, "trials": trials}


def test_check_session_counts_again():
    summary = summ.check_session(make_session([9, 5, 10]))
    assert [g["correct"] for g in summary] == [9, 5, 10]
    assert summary[0]["p"] == pytest.approx(11 / 1024)
    assert [summ.verdict(g["p"]) for g in summary] == [summ.HEARD, summ.NOT_HEARD, summ.HEARD]


def tamper_correct_flag(d):
    d["trials"][0]["correct"] = not d["trials"][0]["correct"]


def tamper_page_count(d):
    d["groups"][0]["correct"] += 1


def tamper_drop_trial(d):
    d["trials"].pop()


def tamper_x_model(d):
    d["trials"][0]["x_model"] = d["trials"][0]["b_model"] if d["trials"][0]["x"] == "A" else d["trials"][0]["a_model"]


def tamper_ab_change(d):
    d["trials"][3]["a_model"], d["trials"][3]["b_model"] = d["trials"][3]["b_model"], d["trials"][3]["a_model"]


def tamper_format(d):
    d["format"] = "something-else"


@pytest.mark.parametrize("tamper", [tamper_correct_flag, tamper_page_count, tamper_drop_trial,
                                    tamper_x_model, tamper_ab_change, tamper_format])
def test_check_session_rejects_bad_files(tamper):
    data = copy.deepcopy(make_session([7, 7, 7]))
    tamper(data)
    with pytest.raises(ValueError):
        summ.check_session(data)


def test_changed_files(tmp_path):
    data = make_session([5, 5, 5])
    (tmp_path / "out").mkdir()
    for g in data["audio"]["groups"]:
        for f in g["files"].values():
            (tmp_path / f["wav"]).write_bytes(b"abc")
            f["sha256"] = make_abx.sha256_of(tmp_path / f["wav"])
    assert summ.changed_files(data, root=tmp_path) == []
    first = data["audio"]["groups"][0]["files"]["baseline"]["wav"]
    (tmp_path / first).write_bytes(b"changed")
    assert summ.changed_files(data, root=tmp_path) == [first]


def test_write_md(tmp_path):
    data = make_session([9, 5, 10])
    sessions = [("a.json", data, summ.check_session(data), []),
                ("b.json", data, summ.check_session(data), [])]
    vq = {(s, k): -0.1 for s, k in make_abx.GROUPS}
    path = tmp_path / "abx.md"
    summ.write_md(sessions, vq, path)
    text = path.read_text()
    assert "9 / 10" in text and "| 0.011 |" in text
    assert "All result files together" in text and "18 / 20" in text
    assert "听不出" in text


def test_md_text_is_safe_in_a_table():
    assert summ.md_text("a|b <i>c</i>\nd") == "a\\|b &lt;i&gt;c&lt;/i&gt; d"
