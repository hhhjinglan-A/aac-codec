"""End-to-end tests: encode.py + decode.py.

These tests use harpsichord.wav (a development file, allowed for tuning).
They never use castanets.wav.
"""

import ast
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

import decode
import encode
from codec import mdct
from codec.bands import BAND_HI_HZ, band_sum
from codec.constants import FS

ROOT = Path(__file__).resolve().parent.parent
PYTHON = sys.executable
SOURCE = ROOT / "audio_in" / "harpsichord.wav"
RATES = [64, 96, 128]
HIGH_RATE = 320

FORBIDDEN_IN_DECODER = {"codec.pam_baseline", "codec.pam_improved", "codec.allocation"}

pytestmark = pytest.mark.skipif(not SOURCE.exists(), reason="run scripts/prepare_audio.py first")


def snr_db(ref, test):
    return 10 * np.log10(np.sum(ref ** 2) / np.sum((ref - test) ** 2))


@pytest.fixture(scope="module")
def harpsichord():
    x, fs = sf.read(str(SOURCE), dtype="float64")
    assert fs == FS
    return x


@pytest.fixture(scope="module")
def encoded(harpsichord, tmp_path_factory):
    """Encode at all test rates once. Returns {kbps: (bin_path, decoded)}."""
    out_dir = tmp_path_factory.mktemp("bins")
    results = {}
    for kbps in RATES + [HIGH_RATE]:
        path = out_dir / f"harpsichord_{kbps}k.bin"
        path.write_bytes(encode.encode_signal(harpsichord, kbps, "baseline"))
        y, _ = decode.decode_bytes(path.read_bytes())
        results[kbps] = (path, y)
    return results


@pytest.mark.parametrize("kbps", RATES)
def test_bit_rate_error_below_1_percent(harpsichord, encoded, kbps):
    path, _ = encoded[kbps]
    duration = len(harpsichord) / FS
    actual_kbps = os.path.getsize(path) * 8 / duration / 1000   # real file size
    assert abs(actual_kbps - kbps) / kbps < 0.01


@pytest.mark.parametrize("kbps", RATES + [HIGH_RATE])
def test_decoded_length_matches(harpsichord, encoded, kbps):
    _, y = encoded[kbps]
    assert len(y) == len(harpsichord)


def snr_below_db(ref, test, max_hz):
    """SNR using only the bands whose top edge is <= max_hz (MDCT domain)."""
    keep = BAND_HI_HZ <= max_hz
    sig = band_sum(mdct.mdct_analysis(ref) ** 2)[:, keep].sum()
    err = band_sum((mdct.mdct_analysis(ref) - mdct.mdct_analysis(test)) ** 2)[:, keep].sum()
    return 10 * np.log10(sig / err)


def test_snr_grows_with_rate(harpsichord, encoded):
    snr = {k: snr_db(harpsichord, encoded[k][1]) for k in RATES + [HIGH_RATE]}
    assert snr[64] < snr[96] < snr[128] < snr[HIGH_RATE]
    # Full-band SNR is capped by bands above ~17 kHz: the ATH there is
    # > 100 dB SPL, so the PAM says they are not audible and they get no
    # bits. So we check the full band against the lowest rate ...
    assert snr[HIGH_RATE] > snr[64] + 8.0
    # ... and the audible range (< 16 kHz) against 128 kb/s.
    low = {k: snr_below_db(harpsichord, encoded[k][1], 16000) for k in (128, HIGH_RATE)}
    assert low[HIGH_RATE] > low[128] + 20.0


def test_improved_model_same_format_and_rate(harpsichord, encoded, tmp_path):
    path = tmp_path / "improved_96k.bin"
    path.write_bytes(encode.encode_signal(harpsichord, 96, "improved"))
    y, header = decode.decode_bytes(path.read_bytes())
    assert header.model_id == 1
    assert len(y) == len(harpsichord)
    actual_kbps = os.path.getsize(path) * 8 / (len(harpsichord) / FS) / 1000
    assert abs(actual_kbps - 96) / 96 < 0.01
    # Same format: same header size, so the same total size budget.
    assert abs(os.path.getsize(path) - os.path.getsize(encoded[96][0])) < 16


def test_header_stores_the_settings(harpsichord, encoded):
    _, header = decode.decode_bytes(encoded[96][0].read_bytes())
    assert header.sample_rate == FS
    assert header.num_samples == len(harpsichord)
    assert header.target_kbps == 96
    assert header.model_id == 0


def test_decoder_in_fresh_process_without_original_audio(harpsichord, tmp_path):
    """Encode a temporary copy, delete it, then decode in a new process.

    The temporary copy is the only "original" of this .bin file: it is a
    changed excerpt (2 s, gain 0.8) with a random name, so the decoder
    cannot find it anywhere else. The real audio_in/ files are not touched.
    """
    ref = np.round(harpsichord[FS:3 * FS] * 0.8 * 32768) / 32768
    wav = tmp_path / f"clip_{secrets.token_hex(4)}.wav"
    sf.write(str(wav), (ref * 32768).astype(np.int16), FS, subtype="PCM_16")
    bin_path = tmp_path / "clip.bin"
    out_wav = tmp_path / "decoded.wav"

    subprocess.run([PYTHON, str(ROOT / "encode.py"), str(wav), str(bin_path), "--kbps", "128"],
                   check=True, capture_output=True, cwd=tmp_path)
    wav.unlink()                                   # delete the original audio
    assert not wav.exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["clip.bin"]

    done = subprocess.run([PYTHON, str(ROOT / "decode.py"), str(bin_path), str(out_wav)],
                          capture_output=True, text=True, cwd=tmp_path)
    assert done.returncode == 0, done.stderr

    y, fs = sf.read(str(out_wav), dtype="float64")
    info = sf.info(str(out_wav))
    assert fs == FS and info.channels == 1 and info.subtype == "PCM_16"
    assert len(y) == len(ref)
    assert snr_db(ref, y) > 10.0                    # it really is this clip


def test_decoder_does_not_load_pam_or_allocation(encoded, tmp_path):
    """Run decode.main() in a new process and list the loaded codec modules."""
    bin_path, _ = encoded[64]
    code = (
        "import json, sys\n"
        f"sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'src')!r}]\n"
        "import decode\n"
        f"decode.main([{str(bin_path)!r}, {str(tmp_path / 'out.wav')!r}])\n"
        "print(json.dumps(sorted(m for m in sys.modules if m.startswith('codec'))))\n"
    )
    done = subprocess.run([PYTHON, "-c", code], capture_output=True, text=True, cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    loaded = set(json.loads(done.stdout.strip().splitlines()[-1]))
    assert "codec.mdct" in loaded
    assert not loaded & FORBIDDEN_IN_DECODER


def test_codec_never_calls_an_external_encoder():
    """ffmpeg is only allowed for the anchors in scripts/run_all.py."""
    files = [ROOT / "encode.py", ROOT / "decode.py", *sorted((ROOT / "src" / "codec").glob("*.py"))]
    for path in files:
        text = path.read_text().lower()
        for word in ("ffmpeg", "subprocess", "os.system", "libopus", "fdk"):
            assert word not in text, f"{path.name} mentions {word}"


def test_decode_py_source_has_no_forbidden_imports():
    tree = ast.parse((ROOT / "decode.py").read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names |= {f"{node.module}.{a.name}" for a in node.names}
    assert not any(n.startswith(f) for n in names for f in FORBIDDEN_IN_DECODER)
    assert "codec.pam_baseline" not in names and "encode" not in names
