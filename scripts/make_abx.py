"""Make the audio data for the ABX listening test page (abx/index.html).

ABX test: you hear A, B and X. A and B are two versions. X is the same as A
or the same as B (chosen at random). You say which one X is. If you are
right much more often than by guessing, you can hear a difference.

The page must work when you open it straight from the disk (no server).
A browser does not let such a page read other files with JavaScript, but it
can load a <script> file. So this script puts the six decoded WAV files into
one JavaScript file, abx/audio.js, as base64 text. (Base64 writes bytes as
plain letters.) The samples are the raw 16-bit values, not changed.

The groups were chosen from the clearest ViSQOL differences
(results/conclusion.md): speech 32 kb/s, harpsichord 48 kb/s and
castanets 48 kb/s. Each group: baseline PAM vs improved PAM.

The WAV paths come from the test_wav column of results/results.csv, so the
page plays the same files that ViSQOL scored. abx/audio.js is about 8 MB and
is not in git (.gitignore).

Run:
    .venv/bin/python scripts/make_abx.py
"""

import base64
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import run_all  # noqa: E402
from codec.constants import FS, PCM_BITS  # noqa: E402

# Test design. It is fixed before the test.
GROUPS = [("speech", 32), ("harpsichord", 48), ("castanets", 48)]   # (source, kb/s)
MODELS = ("baseline", "improved")
TRIALS_PER_GROUP = 10
ALPHA = 0.05            # p < ALPHA (one-sided binomial test) -> "can hear a difference"

DATA_FORMAT = "aac-codec-abx-audio-v1"
OUT_JS = ROOT / "abx" / "audio.js"


def group_id(source, kbps):
    """Name of one group, for example 'speech_32k'."""
    return f"{source}_{kbps}k"


def find_wavs(rows, groups=GROUPS):
    """Find the decoded WAV of my codec for each group and model.

    rows: rows of results.csv (from run_all.read_results).
    Returns {(source, kbps, model): test_wav path relative to the project}.
    ValueError if one is missing.
    """
    found = {(r["source"], r["target_kbps"], r["model"]): r["test_wav"]
             for r in rows if r["kind"] == "mine" and r["model"] in MODELS}
    wavs = {}
    for source, kbps in groups:
        for model in MODELS:
            key = (source, kbps, model)
            if key not in found:
                raise ValueError(f"no row in results.csv for {key}")
            wavs[key] = found[key]
    return wavs


def read_pcm16(path):
    """Read a 48 kHz, mono, 16-bit WAV file.

    Returns the samples as int16, shape (num_samples,), with no change.
    ValueError if the file has another format.
    """
    info = sf.info(str(path))
    if info.samplerate != FS or info.channels != 1 or info.subtype != f"PCM_{PCM_BITS}":
        raise ValueError(f"{path}: need {FS} Hz, mono, PCM_{PCM_BITS}; got "
                         f"{info.samplerate} Hz, {info.channels} ch, {info.subtype}")
    x, _ = sf.read(str(path), dtype="int16")
    return x


def pcm16_to_base64(x):
    """int16 samples -> base64 text of the little-endian bytes."""
    return base64.b64encode(np.asarray(x, dtype="<i2").tobytes()).decode("ascii")


def base64_to_pcm16(text):
    """The inverse of pcm16_to_base64 (used by the tests)."""
    return np.frombuffer(base64.b64decode(text), dtype="<i2")


def sha256_of(path):
    """SHA-256 of a file (hex text). It shows later if a file has changed."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rms_db(x):
    """Level of int16 samples in dB relative to full scale."""
    x = np.asarray(x, dtype=np.float64) / 2 ** (PCM_BITS - 1)
    return 10 * np.log10(np.mean(x ** 2) + 1e-20)


def build_data(rows, root=ROOT):
    """Make the data object for abx/audio.js.

    Each group has the file info (path, SHA-256, length, level) and the
    samples of both models as base64 text.
    """
    wavs = find_wavs(rows)
    groups = []
    for source, kbps in GROUPS:
        files, pcm = {}, {}
        for model in MODELS:
            rel = wavs[(source, kbps, model)]
            x = read_pcm16(root / rel)
            files[model] = {"wav": rel, "sha256": sha256_of(root / rel),
                            "samples": int(len(x)), "rms_dbfs": round(float(rms_db(x)), 3)}
            pcm[model] = pcm16_to_base64(x)
        if files["baseline"]["samples"] != files["improved"]["samples"]:
            raise ValueError(f"{source} {kbps} kb/s: the two files have different lengths")
        groups.append({"id": group_id(source, kbps), "source": source, "target_kbps": kbps,
                       "files": files, "pcm16": pcm})
    return {"format": DATA_FORMAT,
            "made": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sample_rate": FS, "trials_per_group": TRIALS_PER_GROUP, "alpha": ALPHA,
            "models": list(MODELS), "groups": groups}


def write_js(data, path=OUT_JS):
    """Write the data as one JavaScript file that sets window.ABX_DATA."""
    path.parent.mkdir(parents=True, exist_ok=True)
    head = "// Made by scripts/make_abx.py. Do not edit. Not in git (large).\n"
    path.write_text(head + "window.ABX_DATA = " + json.dumps(data) + ";\n")


def main():
    rows = run_all.read_results()
    data = build_data(rows)
    write_js(data)
    size_mb = OUT_JS.stat().st_size / 1e6
    print(f"Wrote {OUT_JS.relative_to(ROOT)} ({size_mb:.1f} MB)")
    for g in data["groups"]:
        b, i = g["files"]["baseline"], g["files"]["improved"]
        print(f"  {g['id']:16s} {b['samples'] / FS:.2f} s   level improved - baseline "
              f"{i['rms_dbfs'] - b['rms_dbfs']:+.3f} dB")
    print("Open abx/index.html in a browser.")


if __name__ == "__main__":
    main()
