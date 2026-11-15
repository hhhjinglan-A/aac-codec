"""Compare the two PAMs on one frame.

Top: input spectrum, ATH, baseline masking curve, improved masking curve,
     and the improved model's tonal / noise maskers.
Bottom: bits per coefficient in each band for both models. Both use the
     SAME bit budget (the average frame budget at --kbps), so the only
     difference is the PAM.

Run:
    .venv/bin/python scripts/plot_pam_compare.py --file harpsichord.wav --frame 94 --kbps 64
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

from codec import mdct, pam_baseline, pam_improved  # noqa: E402
from codec.allocation import allocate  # noqa: E402
from codec.bands import BAND_HI_HZ, BAND_LO_HZ  # noqa: E402
from codec.constants import FS, HOP, NUM_COEFFS  # noqa: E402

HELD_OUT = {"castanets.wav"}

SURFACE, TEXT, TEXT_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SPECTRUM = "#a3a29c"     # context, so a quiet gray
ATH = "#52514e"
BASELINE = "#2a78d6"     # series 1
IMPROVED = "#eb6834"     # series 2
F_MIN = 20.0


def style_axis(ax):
    ax.set_facecolor(SURFACE)
    ax.grid(True, which="major", color=GRID, lw=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", default="harpsichord.wav")
    parser.add_argument("--frame", type=int, default=94)
    parser.add_argument("--kbps", type=int, default=64)
    args = parser.parse_args()
    if args.file in HELD_OUT:
        raise SystemExit(f"{args.file} is the held-out test file: do not use it to compare PAMs.")

    x, fs = sf.read(str(ROOT / "audio_in" / args.file), dtype="float64")
    frames = mdct.frame_signal(x)
    t = args.frame
    coeffs = mdct.mdct_frames(frames[t:t + 1])[0]
    base = pam_baseline.analyze(frames[t])
    impr = pam_improved.analyze(frames[t])

    budget = int(args.kbps * 1000 * NUM_COEFFS / FS)        # average bits per frame
    bits_base = allocate(coeffs, base.smr_db, budget).bits
    bits_impr = allocate(coeffs, impr.smr_db, budget).bits

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 8), sharex=True, facecolor=SURFACE,
                                   gridspec_kw={"height_ratios": [2.2, 1]})
    f = base.freqs_hz[1:]
    ax1.plot(f, base.spectrum_db[1:], color=SPECTRUM, lw=0.9, label="Input spectrum")
    ax1.plot(f, base.ath_db[1:], color=ATH, lw=1.3, ls="--", label="ATH")
    ax1.plot(f, base.threshold_db[1:], color=BASELINE, lw=2, label="Baseline masking curve")
    ax1.plot(f, impr.threshold_db[1:], color=IMPROVED, lw=2, label="Improved masking curve")
    tb, nb = impr.masker_bins[impr.masker_tonal], impr.masker_bins[~impr.masker_tonal]
    ax1.plot(impr.freqs_hz[tb], impr.masker_db[impr.masker_tonal], ls="none", marker="v", ms=7,
             mfc=IMPROVED, mec=SURFACE, mew=1, label=f"Tonal maskers ({len(tb)})")
    ax1.plot(impr.freqs_hz[nb], impr.masker_db[~impr.masker_tonal], ls="none", marker="s", ms=6,
             mfc=SURFACE, mec=IMPROVED, mew=1.5, label=f"Noise maskers ({len(nb)})")

    ax1.set_xscale("log")
    ax1.set_xlim(F_MIN, FS / 2)
    ax1.set_ylim(min(-10.0, float(np.percentile(base.spectrum_db, 5)) - 5),
                 max(100.0, float(impr.masker_db.max(initial=0)) + 10))
    ax1.set_ylabel("Level (dB SPL)", color=TEXT_2)
    style_axis(ax1)
    center = t * HOP / FS
    ax1.set_title(f"{Path(args.file).stem} - frame {t}, t = {center:.3f} s: baseline vs improved PAM",
                  color=TEXT, loc="left", fontsize=11, pad=46)
    leg = ax1.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=3, frameon=False,
                     fontsize=9, borderaxespad=0.3)
    for txt in leg.get_texts():
        txt.set_color(TEXT)

    edges = np.r_[BAND_LO_HZ, BAND_HI_HZ[-1]].astype(float)
    edges[0] = F_MIN                                        # log axis cannot show 0 Hz
    ax2.stairs(bits_base, edges, color=BASELINE, lw=2,
               label=f"Baseline ({int(np.sum(bits_base > 0))} bands coded)")
    ax2.stairs(bits_impr, edges, color=IMPROVED, lw=2,
               label=f"Improved ({int(np.sum(bits_impr > 0))} bands coded)")
    ax2.set_ylabel("Bits per coefficient", color=TEXT_2)
    ax2.set_ylim(0, max(bits_base.max(), bits_impr.max()) + 1)
    ax2.set_xticks([20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000])
    ax2.set_xticklabels(["20", "50", "100", "200", "500", "1k", "2k", "5k", "10k", "20k"])
    ax2.set_xlabel("Frequency (Hz)", color=TEXT_2)
    style_axis(ax2)
    leg2 = ax2.legend(loc="upper right", frameon=False, fontsize=9)
    for txt in leg2.get_texts():
        txt.set_color(TEXT)

    fig.tight_layout(rect=(0, 0.035, 1, 1))
    fig.text(0.01, 0.01, f"Bit allocation: same budget for both models = average frame budget at "
             f"{args.kbps} kb/s ({budget} bits). Where only orange shows, both models give the "
             "same bits. Full-scale sine = 96 dB SPL.",
             ha="left", va="bottom", fontsize=8, color=TEXT_2)
    out = ROOT / "figures" / f"pam_compare_{Path(args.file).stem}_frame{t:04d}.png"
    fig.savefig(out, dpi=150, facecolor=SURFACE)
    plt.close(fig)

    print(f"frame {t} ({center:.3f} s), budget {budget} bits")
    print(f"maskers: baseline {len(base.masker_bins)}, improved {len(tb)} tonal + {len(nb)} noise")
    print(f"bits per band baseline: {bits_base.tolist()}")
    print(f"bits per band improved: {bits_impr.tolist()}")
    print(f"Saved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
