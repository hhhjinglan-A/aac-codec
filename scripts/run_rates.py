"""Encode and decode one file at several bit rates, then report and plot.

For each rate this script runs encode.py and decode.py as separate
processes (like a real user), then prints:
  actual bit rate, file size, compression ratio, SNR.
It also reads the .bin files to find the average bits of each band,
and draws them.

Outputs:
  audio_out/<name>_<model>_<rate>k.bin and .wav
  results/rates_<name>_<model>.md
  figures/bits_per_band_<name>_<model>.png

Run:
    .venv/bin/python scripts/run_rates.py --file harpsichord.wav --rates 64 96 128
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from codec import mdct  # noqa: E402
from codec.bands import BAND_CENTER_HZ, BAND_HI_HZ, BAND_WIDTH, NUM_BANDS, band_sum  # noqa: E402
from codec.bitstream import BitReader, read_frame, read_header  # noqa: E402
from codec.constants import FS, REFERENCE_KBPS, SF_INDEX_BITS  # noqa: E402

HELD_OUT = {"castanets.wav"}
AUDIBLE_LIMIT_HZ = 16000

# Chart colors (light theme): categorical slots 1-3, then text and grid.
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
SURFACE, TEXT, TEXT_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"


def snr_db(ref, test):
    """Full-band SNR in dB."""
    return 10 * np.log10(np.sum(ref ** 2) / np.sum((ref - test) ** 2))


def snr_below_db(ref, test, max_hz):
    """SNR using only bands with top edge <= max_hz (in the MDCT domain)."""
    keep = BAND_HI_HZ <= max_hz
    a, b = mdct.mdct_analysis(ref), mdct.mdct_analysis(test)
    return 10 * np.log10(band_sum(a ** 2)[:, keep].sum() / band_sum((a - b) ** 2)[:, keep].sum())


def read_allocation(bin_path):
    """Bits per coefficient of every band in every frame, shape (frames, 49)."""
    reader = BitReader(bin_path.read_bytes())
    header = read_header(reader)
    return np.array([read_frame(reader)[0] for _ in range(header.num_frames)])


def run(cmd):
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(done.stderr)


def style_axis(ax):
    ax.set_facecolor(SURFACE)
    ax.grid(True, axis="y", color=GRID, lw=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2)


def plot_bits(rows, stem, model, out_path):
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7.2), sharex=True, facecolor=SURFACE)
    x = np.arange(NUM_BANDS)
    for i, r in enumerate(rows):
        sound = r["alloc"].any(axis=1)                   # skip silent frames
        alloc = r["alloc"][sound]
        per_coef = alloc.mean(axis=0)
        per_frame = np.where(alloc > 0, alloc * BAND_WIDTH + SF_INDEX_BITS, 0).mean(axis=0)
        label = f"{r['kbps']} kb/s"
        ax1.plot(x, per_coef, color=SERIES[i], lw=2, marker="o", ms=4,
                 mec=SURFACE, mew=0.8, label=label)
        ax2.plot(x, per_frame, color=SERIES[i], lw=2, marker="o", ms=4,
                 mec=SURFACE, mew=0.8, label=label)

    style_axis(ax1)
    style_axis(ax2)
    ax1.set_ylabel("Bits per coefficient", color=TEXT_2)
    ax2.set_ylabel("Bits per frame\n(values + scalefactor)", color=TEXT_2)
    ticks = np.arange(0, NUM_BANDS, 4)
    ax2.set_xticks(ticks)
    ax2.set_xticklabels([f"{b}\n{BAND_CENTER_HZ[b] / 1000:.2g}k" if BAND_CENTER_HZ[b] >= 1000
                         else f"{b}\n{BAND_CENTER_HZ[b]:.0f}" for b in ticks])
    ax2.set_xlabel("Band index / center frequency (Hz)", color=TEXT_2)
    ax1.set_title(f"{stem}: average bit allocation per band ({model} PAM)",
                  color=TEXT, loc="left", fontsize=11, pad=28)
    leg = ax1.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=len(rows),
                     frameon=False, fontsize=9, borderaxespad=0.3)
    for t in leg.get_texts():
        t.set_color(TEXT)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.text(0.01, 0.01, "Average over frames with sound (silent frames left out). "
             "Bands above about 16 kHz get (almost) no bits: the ATH rises very fast there.",
             ha="left", va="bottom", fontsize=8, color=TEXT_2)
    out_path.parent.mkdir(exist_ok=True)
    fig.savefig(out_path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", default="harpsichord.wav", help="file in audio_in/")
    parser.add_argument("--rates", type=int, nargs="+", default=[64, 96, 128])
    parser.add_argument("--model", default="baseline")
    args = parser.parse_args()

    if args.file in HELD_OUT:
        print(f"WARNING: {args.file} is the held-out test file. "
              "Do not use these results to tune the PAM.")

    src = ROOT / "audio_in" / args.file
    stem = Path(args.file).stem
    out_dir = ROOT / "audio_out"
    out_dir.mkdir(exist_ok=True)
    x, fs = sf.read(str(src), dtype="float64")
    duration = len(x) / FS

    rows = []
    for kbps in args.rates:
        bin_path = out_dir / f"{stem}_{args.model}_{kbps}k.bin"
        wav_path = out_dir / f"{stem}_{args.model}_{kbps}k.wav"
        run([sys.executable, str(ROOT / "encode.py"), str(src), str(bin_path),
             "--kbps", str(kbps), "--model", args.model])
        run([sys.executable, str(ROOT / "decode.py"), str(bin_path), str(wav_path)])

        y, _ = sf.read(str(wav_path), dtype="float64")
        size = os.path.getsize(bin_path)
        actual = size * 8 / duration / 1000
        rows.append({
            "kbps": kbps, "size": size, "actual": actual,
            "error": 100 * (actual / kbps - 1), "ratio": REFERENCE_KBPS / actual,
            "snr": snr_db(x, y), "snr_low": snr_below_db(x, y, AUDIBLE_LIMIT_HZ),
            "length_ok": len(y) == len(x), "alloc": read_allocation(bin_path),
        })

    lines = [
        f"# {stem}: bit rate test ({args.model} PAM)",
        "",
        f"Input: audio_in/{args.file}, {len(x)} samples, {duration:.3f} s, 48 kHz mono 16-bit.",
        f"Reference (no compression): {REFERENCE_KBPS:.0f} kb/s.",
        "Actual rate = .bin file size x 8 / duration (header, side info and padding included).",
        f"SNR < {AUDIBLE_LIMIT_HZ // 1000} kHz uses only bands below {AUDIBLE_LIMIT_HZ} Hz (MDCT domain).",
        "",
        "| Target (kb/s) | Actual (kb/s) | Error | File size (bytes) | Compression ratio "
        f"| SNR full band (dB) | SNR < {AUDIBLE_LIMIT_HZ // 1000} kHz (dB) | Length OK |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['kbps']} | {r['actual']:.3f} | {r['error']:+.3f} % | {r['size']} "
                     f"| {r['ratio']:.2f} : 1 | {r['snr']:.2f} | {r['snr_low']:.2f} "
                     f"| {'yes' if r['length_ok'] else 'NO'} |")
    text = "\n".join(lines) + "\n"
    results = ROOT / "results" / f"rates_{stem}_{args.model}.md"
    results.parent.mkdir(exist_ok=True)
    results.write_text(text)

    fig_path = ROOT / "figures" / f"bits_per_band_{stem}_{args.model}.png"
    plot_bits(rows, stem, args.model, fig_path)

    print(text)
    print(f"Saved {results.relative_to(ROOT)} and {fig_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
