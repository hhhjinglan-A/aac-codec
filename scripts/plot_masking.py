"""Plot one frame: input spectrum + ATH + global masking curve.

The frame is the same 2048-sample frame that the MDCT uses.
Frequency axis is log (Hz). Level axis is dB SPL, where a full-scale
sine = 96 dB SPL (see pam_baseline.FULL_SCALE_SPL_DB).

Run:
    .venv/bin/python scripts/plot_masking.py --file harpsichord.wav --time 2.0
    .venv/bin/python scripts/plot_masking.py --file speech.wav --frame 150
"""

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from codec import mdct, pam_baseline  # noqa: E402
from codec.constants import FS, HOP  # noqa: E402

HELD_OUT = {"castanets.wav"}

# Chart colors (light theme).
SURFACE = "#fcfcfb"
TEXT = "#0b0b0b"
TEXT_2 = "#52514e"
GRID = "#e4e3df"
SPECTRUM = "#2a78d6"    # series 1 (blue)
THRESHOLD = "#eb6834"   # series 2 (orange)
ATH = "#52514e"         # reference line (gray)


def frame_center_time(t):
    """Center time of frame t in the original signal, in seconds.

    Frame t covers original samples (t-1)*HOP .. (t+1)*HOP - 1,
    because of the HOP zeros added at the start.
    """
    return t * HOP / FS


def plot_frame(result, title, out_path):
    f = result.freqs_hz[1:]  # skip 0 Hz on a log axis
    fig, ax = plt.subplots(figsize=(10, 5.2), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)

    ax.plot(f, result.spectrum_db[1:], color=SPECTRUM, lw=1.0, label="Input spectrum (Hann FFT)")
    ax.plot(f, result.ath_db[1:], color=ATH, lw=1.5, ls="--", label="ATH (Terhardt)")
    ax.plot(f, result.threshold_db[1:], color=THRESHOLD, lw=2.0, label="Global masking curve")
    mk = result.masker_bins
    ax.plot(result.freqs_hz[mk], result.spectrum_db[mk], ls="none", marker="o", ms=3.5,
            mfc=SPECTRUM, mec=SURFACE, mew=0.8, label=f"Maskers ({len(mk)})")

    ax.set_xscale("log")
    ax.set_xlim(20, FS / 2)
    top = max(110.0, float(result.spectrum_db.max()) + 5)
    bottom = min(-10.0, float(np.percentile(result.spectrum_db, 5)) - 5)
    ax.set_ylim(bottom, top)
    ax.set_xticks([20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000])
    ax.set_xticklabels(["20", "50", "100", "200", "500", "1k", "2k", "5k", "10k", "20k"])
    ax.set_xlabel("Frequency (Hz)", color=TEXT_2)
    ax.set_ylabel("Level (dB SPL)", color=TEXT_2)
    ax.set_title(title, color=TEXT, loc="left", fontsize=11, pad=30)
    ax.grid(True, which="major", color=GRID, lw=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2)
    # Legend in one row above the plot, so it never covers the curves.
    leg = ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=4,
                    frameon=False, fontsize=9, borderaxespad=0.3)
    for text in leg.get_texts():
        text.set_color(TEXT)

    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.text(0.01, 0.01, f"Calibration: full-scale sine = {pam_baseline.FULL_SCALE_SPL_DB:.0f} dB SPL. "
             "Frame = the same 2048 samples as the MDCT frame.",
             ha="left", va="bottom", fontsize=8, color=TEXT_2)
    out_path.parent.mkdir(exist_ok=True)
    fig.savefig(out_path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", default="harpsichord.wav", help="file in audio_in/")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--frame", type=int, help="frame number")
    group.add_argument("--time", type=float, help="time in seconds (picks the nearest frame)")
    args = parser.parse_args()

    if args.file in HELD_OUT:
        print(f"WARNING: {args.file} is the held-out test file. "
              "Do not use this plot to tune the PAM.")

    x, fs = sf.read(str(ROOT / "audio_in" / args.file), dtype="float64")
    if fs != FS or x.ndim != 1:
        raise SystemExit(f"{args.file} must be {FS} Hz mono")
    frames = mdct.frame_signal(x)

    if args.frame is not None:
        t = args.frame
    else:
        t = int(round((2.0 if args.time is None else args.time) * FS / HOP))
    if not 0 <= t < len(frames):
        raise SystemExit(f"frame must be 0 .. {len(frames) - 1}")

    result = pam_baseline.analyze(frames[t])
    center = frame_center_time(t)
    start, end = max(0.0, center - HOP / FS), center + HOP / FS
    stem = Path(args.file).stem
    title = (f"{stem} - frame {t}, t = {center:.3f} s "
             f"(frame covers {start:.3f}-{end:.3f} s) - baseline PAM")
    out = ROOT / "figures" / f"masking_{stem}_frame{t:04d}.png"
    plot_frame(result, title, out)

    print(f"frame {t}: center {center:.3f} s, {len(result.masker_bins)} maskers")
    print(f"SMR per band (dB): {np.round(result.smr_db, 1)}")
    print(f"Saved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
