"""Check MDCT -> inverse MDCT with no quantization, and write a table.

For each test signal we print the max error, the RMS error and the SNR.
The table is saved to results/reconstruction.md for the report.

Run:
    .venv/bin/python scripts/report_reconstruction.py
"""

import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from codec import mdct  # noqa: E402
from codec.constants import FRAME_LEN, HOP  # noqa: E402

AUDIO_IN = ROOT / "audio_in"
OUT_FILE = ROOT / "results" / "reconstruction.md"

LENGTHS = [1, 2, 100, 1023, 1024, 1025, 2048, 12345, 480000]
IMPULSE_LENGTHS = [1024, 12345]
AUDIO_FILES = ["speech.wav", "harpsichord.wav", "castanets.wav"]


def measure(x):
    """Run analysis + synthesis. Return (length_ok, max_err, rms_err, snr_db)."""
    y = mdct.mdct_synthesis(mdct.mdct_analysis(x), len(x))
    err = x - y
    max_err = float(np.max(np.abs(err)))
    rms_err = float(np.sqrt(np.mean(err ** 2)))
    noise = np.sum(err ** 2)
    snr = float("inf") if noise == 0 else 10 * np.log10(np.sum(x ** 2) / noise)
    return len(y) == len(x), max_err, rms_err, snr


def build_cases():
    """Return a list of (group, name, signal)."""
    cases = []
    for n in LENGTHS:
        rng = np.random.default_rng(n)
        cases.append(("random", f"uniform noise, L={n}", rng.uniform(-1, 1, n)))
    for n in IMPULSE_LENGTHS:
        for where, pos in [("start", 0), ("middle", n // 2), ("end", n - 1)]:
            x = np.zeros(n)
            x[pos] = 1.0
            cases.append(("impulse", f"impulse at {where} (n={pos}), L={n}", x))
    for name in AUDIO_FILES:
        path = AUDIO_IN / name
        if path.exists():
            x, _ = sf.read(str(path), dtype="float64")
            cases.append(("audio", f"{name}, L={len(x)}", x))
        else:
            print(f"skip {name}: not found (run scripts/prepare_audio.py)")
    return cases


def fmt_snr(snr):
    return "inf (exact)" if np.isinf(snr) else f"{snr:.1f}"


def main():
    rows = []
    for group, name, x in build_cases():
        ok, max_err, rms_err, snr = measure(x)
        rows.append((group, name, ok, max_err, rms_err, snr))

    worst = max(r[3] for r in rows)
    all_ok = all(r[2] for r in rows) and worst < 1e-10

    lines = [
        "# MDCT reconstruction test (no quantization)",
        "",
        f"MDCT: window {FRAME_LEN}, hop {HOP}, sine window, TDAC overlap-add.",
        "Error = input - output. SNR = 10 log10(sum x^2 / sum error^2).",
        "",
        "| Group | Signal | Length OK | Max error | RMS error | SNR (dB) |",
        "|---|---|---|---|---|---|",
    ]
    for group, name, ok, max_err, rms_err, snr in rows:
        lines.append(f"| {group} | {name} | {'yes' if ok else 'NO'} | "
                     f"{max_err:.2e} | {rms_err:.2e} | {fmt_snr(snr)} |")
    lines += [
        "",
        f"Worst max error: {worst:.2e} (limit 1e-10). "
        f"Result: {'PASS' if all_ok else 'FAIL'}.",
        "",
    ]
    text = "\n".join(lines)

    OUT_FILE.parent.mkdir(exist_ok=True)
    OUT_FILE.write_text(text)
    print(text)
    print(f"Saved to {OUT_FILE.relative_to(ROOT)}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
