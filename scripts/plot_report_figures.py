"""Three figures for the report and the portfolio (print-friendly, same style as the other plots).

  figures/reconstruction_proof.png  MDCT + IMDCT without quantization rebuild harpsichord
  figures/spectrogram_compare.png   harpsichord 48 kb/s: original / baseline / improved
  figures/system_diagram.png        block diagram of the encoder and the decoder

Run (after scripts/run_all.py, because the spectrograms use its outputs):
    .venv/bin/python scripts/plot_report_figures.py
    .venv/bin/python scripts/plot_report_figures.py --only spectrogram
"""

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import make_demo  # noqa: E402
import run_all  # noqa: E402
from codec import mdct  # noqa: E402
from codec.bands import BAND_LO_HZ  # noqa: E402
from codec.constants import FS, HOP, PCM_BITS  # noqa: E402

FIGURES = ROOT / "figures"
DPI = 200                        # for print

# Same colors as the other figures (light theme).
SURFACE = "#fcfcfb"
TEXT = "#0b0b0b"
TEXT_2 = "#52514e"
GRID = "#e4e3df"
BLUE = "#2a78d6"                 # series 1: original / baseline
ORANGE = "#eb6834"               # series 2: rebuilt / improved / marks
BOX = "#ffffff"
# One-hue (blue) scale for the spectrograms: quiet = light, loud = dark.
SPEC_CMAP = LinearSegmentedColormap.from_list(
    "blue_seq", [SURFACE, "#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])

LSB = 1.0 / 2 ** (PCM_BITS - 1)  # one 16-bit step, full scale = 1

# Reconstruction excerpt. The harpsichord file is silent at the very start (0 - 0.57 s)
# and at the end (after 9.37 s), so a cut inside the sound tests the edges for real.
CUT_START_S = 1.0
CUT_END_S = 8.5
SEGMENT_S = (2.000, 2.010)       # short part for the waveform panel
EDGE_SAMPLES = 2 * HOP           # samples shown in each edge panel

# Spectrogram
SPEC_FILE = "harpsichord"
SPEC_KBPS = 48
STFT_N = 2048
STFT_HOP = 512
SPEC_RANGE_DB = 90               # colour scale = (top - 90 dB) .. top
HOLE_HZ = (10000, 16000)


# ---- Small helpers --------------------------------------------------------------------

def style(ax, grid_axis="both"):
    """Shared axis style. grid_axis = 'x', 'y', 'both' or None (no grid)."""
    ax.set_facecolor(SURFACE)
    if grid_axis:
        ax.grid(True, axis=grid_axis, color=GRID, lw=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=9)
    ax.xaxis.label.set_color(TEXT_2)
    ax.yaxis.label.set_color(TEXT_2)


def legend_above(ax, ncol):
    leg = ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=ncol, frameon=False,
                    fontsize=9, borderaxespad=0.3)
    for t in leg.get_texts():
        t.set_color(TEXT)


def footnote(fig, text):
    fig.text(0.01, 0.008, text, ha="left", va="bottom", fontsize=8, color=TEXT_2)


def save(fig, name):
    FIGURES.mkdir(exist_ok=True)
    path = FIGURES / name
    fig.savefig(path, dpi=DPI, facecolor=SURFACE)
    plt.close(fig)
    print(f"Saved {path.relative_to(ROOT)}")
    return path


# ---- 1. Reconstruction proof -----------------------------------------------------------

def rebuild(x):
    """MDCT then inverse MDCT with overlap-add, no quantization. Returns the rebuilt signal."""
    return mdct.mdct_synthesis(mdct.mdct_analysis(x), len(x))


def block_max_abs(err, block=HOP):
    """Largest |error| in each block of `block` samples. Shape (ceil(len / block),)."""
    n = -(-len(err) // block) * block
    padded = np.zeros(n)
    padded[:len(err)] = np.abs(err)
    return padded.reshape(-1, block).max(axis=1)


def plot_reconstruction(name="reconstruction_proof.png"):
    full, fs = sf.read(str(ROOT / "audio_in" / "harpsichord.wav"), dtype="float64")
    assert fs == FS
    full_max = float(np.max(np.abs(full - rebuild(full))))
    # Not a multiple of 1024 samples, so the end padding is tested too.
    x = full[int(CUT_START_S * FS):int(CUT_END_S * FS) - 1]
    y = rebuild(x)
    err = x - y
    max_err = float(np.max(np.abs(err)))
    t = np.arange(len(x)) / FS

    fig = plt.figure(figsize=(11, 9.6), facecolor=SURFACE)
    gs = fig.add_gridspec(3, 2, height_ratios=[1, 1, 1], hspace=0.66, wspace=0.18,
                          left=0.08, right=0.98, top=0.855, bottom=0.1)
    fig.suptitle(f"MDCT without quantization rebuilds the signal: max error {max_err:.1e} "
                 f"(full scale = 1)", x=0.01, y=0.985, ha="left", fontsize=13, color=TEXT)
    fig.text(0.01, 0.935, f"Harpsichord, {CUT_START_S:.1f}-{CUT_END_S:.1f} s ({len(x)} samples). "
             f"Sine window 2048, hop 1024, overlap-add (TDAC). One 16-bit step = {LSB:.1e}.",
             ha="left", fontsize=9.5, color=TEXT_2)
    fig.subplots_adjust(top=0.855)

    # Top: a short part, original and rebuilt on top of each other.
    ax = fig.add_subplot(gs[0, :])
    a, b = (int((s - CUT_START_S) * FS) for s in SEGMENT_S)
    ax.plot(t[a:b] * 1000 + CUT_START_S * 1000, x[a:b], color=BLUE, lw=2.6, label="Original")
    ax.plot(t[a:b] * 1000 + CUT_START_S * 1000, y[a:b], color=ORANGE, lw=1.2, ls=(0, (4, 3)),
            label="Rebuilt (MDCT -> IMDCT)")
    ax.set_xlabel("Time (ms)")
    ax.set_ylabel("Amplitude")
    ax.set_title(f"Waveform, {SEGMENT_S[0]:.3f}-{SEGMENT_S[1]:.3f} s: the two lines lie on top of each other",
                 loc="left", fontsize=10.5, color=TEXT, pad=26)
    style(ax)
    legend_above(ax, 2)

    # Middle: error over time, log axis.
    ax = fig.add_subplot(gs[1, :])
    blk = block_max_abs(err)
    tb = (np.arange(len(blk)) + 0.5) * HOP / FS + CUT_START_S
    ax.semilogy(tb, np.maximum(blk, 1e-18), color=BLUE, lw=1.4, label="Largest |error| in each 1024-sample block")
    ax.axhline(LSB, color=TEXT_2, lw=1.2, ls="--", label="One 16-bit step (1/32768)")
    ax.set_ylim(1e-18, 1e-3)
    ax.set_xlim(CUT_START_S, CUT_START_S + len(x) / FS)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("|error|")
    ax.set_title("Error over time: about 10 orders of magnitude below one 16-bit step",
                 loc="left", fontsize=10.5, color=TEXT, pad=26)
    style(ax)
    legend_above(ax, 2)

    # Bottom: the first and the last 2048 samples (the edges with padding).
    for col, (lo, hi, label) in enumerate([(0, EDGE_SAMPLES, "Start edge"),
                                            (len(x) - EDGE_SAMPLES, len(x), "End edge")]):
        ax = fig.add_subplot(gs[2, col])
        ms = (np.arange(lo, hi) - lo) / FS * 1000
        ax.plot(ms, x[lo:hi], color=BLUE, lw=2.6, label="Original")
        ax.plot(ms, y[lo:hi], color=ORANGE, lw=1.2, ls=(0, (4, 3)), label="Rebuilt")
        ax.axvline(HOP / FS * 1000 if col == 0 else (EDGE_SAMPLES - HOP) / FS * 1000,
                   color=TEXT_2, lw=0.8, ls=":")
        edge_err = float(np.max(np.abs(err[lo:hi])))
        which = "first sample" if col == 0 else "last sample"
        ax.set_title(f"{label}: {which} {x[lo if col == 0 else hi - 1]:+.4f}, "
                     f"max |error| {edge_err:.1e}", loc="left", fontsize=10, color=TEXT, pad=8)
        ax.set_xlabel("Time from the start (ms)" if col == 0 else "Time in the last 2048 samples (ms)")
        if col == 0:
            ax.set_ylabel("Amplitude")
        style(ax)
    footnote(fig, "The cut starts and ends inside the sound, because the full file is silent at both ends "
             f"(there the error is exactly 0). Full 10 s file: max error {full_max:.1e}.\n"
             "Edge samples share MDCT frames with the padding zeros that the codec adds at both ends. "
             "Dotted line: one hop (1024 samples) from the edge.")
    return save(fig, name), max_err


# ---- 2. Spectrograms ---------------------------------------------------------------------

def stft_db(x, n=STFT_N, hop=STFT_HOP):
    """Hann STFT in dBFS (a full-scale sine at a bin centre = 0 dB).

    Returns (db, times_s, freqs_hz): db has shape (n // 2 + 1, frames).
    """
    win = np.hanning(n)
    pad = np.concatenate([np.zeros(n // 2), x, np.zeros(n // 2)])
    frames = np.lib.stride_tricks.sliding_window_view(pad, n)[::hop] * win
    mag = np.abs(np.fft.rfft(frames, axis=1)) / (win.sum() / 2)
    db = 20 * np.log10(np.maximum(mag, 1e-12)).T
    times = np.arange(db.shape[1]) * hop / FS
    freqs = np.arange(n // 2 + 1) * FS / n
    return db, times, freqs


def hole_stats(bin_path, lo_hz=HOLE_HZ[0], hi_hz=HOLE_HZ[1]):
    """Zero-bit bands in lo_hz..hi_hz, from the allocation codes of a .bin file.

    Returns (share in %, zeros per frame): share = 0-bit (frame, band) pairs / all pairs,
    over frames with sound. Bands count when their low edge is in [lo_hz, hi_hz).
    """
    bits, _ = make_demo.read_allocation(bin_path)
    region = (BAND_LO_HZ >= lo_hz) & (BAND_LO_HZ < hi_hz)
    zeros = (bits[:, region] == 0).sum(axis=1)
    sound = bits.any(axis=1)
    return float(100 * zeros[sound].sum() / (sound.sum() * region.sum())), np.where(sound, zeros, 0)


def plot_spectrograms(name="spectrogram_compare.png"):
    rows = {(r["model"]): r for r in run_all.read_results()
            if r["source"] == SPEC_FILE and r["target_kbps"] == SPEC_KBPS and r["kind"] == "mine"}
    ref, _ = sf.read(str(ROOT / "audio_in" / f"{SPEC_FILE}.wav"), dtype="float64")
    panels = [("Original", ref, None, None)]
    for m in run_all.MODELS:
        x, _ = sf.read(str(ROOT / rows[m]["test_wav"]), dtype="float64")
        share, zeros = hole_stats(ROOT / rows[m]["encoded_file"])
        panels.append((f"{m.capitalize()} PAM, {SPEC_KBPS} kb/s", x, share, zeros))
    specs = [stft_db(p[1]) for p in panels]
    top = np.ceil(np.percentile(specs[0][0], 99.9) / 10) * 10
    vmin, vmax = top - SPEC_RANGE_DB, top

    # Where the improved PAM has the most extra 0-bit bands (for the arrow).
    extra = panels[2][3] - panels[1][3]
    t_arrow = (int(np.argmax(extra))) * HOP / FS          # frame centre time

    fig, axes = plt.subplots(3, 1, figsize=(11, 10.5), sharex=True, facecolor=SURFACE,
                             gridspec_kw={"hspace": 0.32, "left": 0.08, "right": 0.88,
                                          "top": 0.9, "bottom": 0.07})
    fig.suptitle(f"Harpsichord at {SPEC_KBPS} kb/s: the improved PAM leaves more holes in 10-16 kHz",
                 x=0.01, y=0.985, ha="left", fontsize=13, color=TEXT)
    fig.text(0.01, 0.945, "Same colour scale in all three panels. White = no energy (below the scale). The dashed box is "
             "10-16 kHz. Holes = bands that got 0 bits (my codec has no noise filling).",
             ha="left", fontsize=9.5, color=TEXT_2)
    for ax, (title, _, share, _), (db, times, freqs) in zip(axes, panels, specs):
        im = ax.pcolormesh(times, freqs / 1000, db, cmap=SPEC_CMAP, vmin=vmin, vmax=vmax,
                           shading="auto", rasterized=True)
        ax.set_ylim(0, FS / 2 / 1000)
        ax.set_yticks(range(0, 25, 4))
        ax.set_ylabel("Frequency (kHz)")
        if share is not None:
            title += f": {share:.1f} % of the 10-16 kHz band-frames got 0 bits"
            ax.add_patch(Rectangle((times[0], HOLE_HZ[0] / 1000), times[-1] - times[0],
                                   (HOLE_HZ[1] - HOLE_HZ[0]) / 1000, fill=False, ec=ORANGE,
                                   lw=1.4, ls=(0, (5, 3))))
            # The file is silent before 0.57 s, so the label does not hide any data there.
            ax.text(0.05, HOLE_HZ[1] / 1000 - 0.5, "10-16\nkHz", color=ORANGE, fontsize=8.5,
                    va="top", ha="left", fontweight="bold")
        ax.set_title(title, loc="left", fontsize=10.5, color=TEXT, pad=6)
        style(ax, grid_axis=None)
        ax.set_facecolor(SURFACE)
    axes[-1].set_xlabel("Time (s)")
    ax = axes[2]
    ax.annotate(f"more empty bands here\n({int(extra.max())} more 0-bit bands than baseline in this frame)",
                xy=(t_arrow, 13.0), xytext=(t_arrow + (1.2 if t_arrow < 7 else -4.2), 20.5),
                color=TEXT, fontsize=9, ha="left",
                arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=1.8),
                bbox=dict(boxstyle="round,pad=0.3", fc=BOX, ec=ORANGE, lw=1))
    cax = fig.add_axes([0.9, 0.07, 0.015, 0.83])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("Level (dBFS)", color=TEXT_2)
    cb.ax.tick_params(colors=TEXT_2, labelsize=9)
    cb.outline.set_edgecolor(GRID)
    footnote(fig, f"Hann STFT, {STFT_N} points, hop {STFT_HOP}. 0-bit shares are read from the allocation "
             "codes in the .bin files (frames with sound only; bands whose low edge is in 10-16 kHz).")
    return save(fig, name), (panels[1][2], panels[2][2])


# ---- 3. System diagram ----------------------------------------------------------------

BOX_PAD = 0.012                  # the rounded box is drawn this much bigger than w x h
GAP = BOX_PAD + 0.004            # arrows stop this far from the w x h edge


def _box(ax, x, y, w, h, title, sub="", edge=GRID, fill=BOX, lw=1.2, bold=False):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                boxstyle=f"round,pad={BOX_PAD},rounding_size=0.018",
                                fc=fill, ec=edge, lw=lw))
    ax.text(x, y + (0.022 if sub else 0), title, ha="center", va="center", fontsize=10.5, color=TEXT,
            fontweight="bold" if bold else "normal")
    if sub:
        ax.text(x, y - 0.035, sub, ha="center", va="center", fontsize=8, color=TEXT_2, linespacing=1.25)


def _arrow(ax, a, b, label="", color=TEXT_2, label_xy=None, rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=13, color=color, lw=1.4,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0))
    if label:
        lx, ly = label_xy or ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.03)
        ax.text(lx, ly, label, ha="center", va="center", fontsize=8.5, color=color,
                bbox=dict(boxstyle="round,pad=0.15", fc=SURFACE, ec="none"))


def _line(ax, a, b, color=TEXT_2):
    ax.plot([a[0], b[0]], [a[1], b[1]], color=color, lw=1.4, solid_capstyle="butt")


def plot_system_diagram(name="system_diagram.png"):
    fig = plt.figure(figsize=(12, 6.2), facecolor=SURFACE)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1.6)
    ax.set_ylim(0, 0.83)
    ax.axis("off")
    ax.text(0.02, 0.795, "System diagram: encoder and decoder", fontsize=13, color=TEXT, va="center")

    h = 0.11
    ye, yp, yd = 0.62, 0.395, 0.145               # rows: encoder, PAM, decoder
    lane = "#f3f2ef"
    ax.add_patch(FancyBboxPatch((0.02, 0.285), 1.56, 0.47, boxstyle="round,pad=0,rounding_size=0.02",
                                fc=lane, ec="none"))
    ax.text(0.04, 0.732, "ENCODER  (encode.py)", fontsize=9, color=TEXT_2, fontweight="bold", va="center")
    ax.add_patch(FancyBboxPatch((0.02, 0.04), 1.56, 0.225, boxstyle="round,pad=0,rounding_size=0.02",
                                fc=lane, ec="none"))
    ax.text(0.04, 0.243, "DECODER  (decode.py): reads only the .bin file; it does not import "
            "the PAM or the bit allocation", fontsize=9, color=TEXT_2, fontweight="bold", va="center")

    # Encoder row, left to right, even spacing.
    w = 0.165
    xs = [0.13 + i * 0.2245 for i in range(7)]
    enc = [("Input WAV", "48 kHz, mono\n16-bit"),
           ("Framing", "2048 samples\nhop 1024"),
           ("MDCT", "sine window\n1024 coefficients"),
           ("Bit allocation", "greedy NMR\n+ bit reservoir"),
           ("Quantizer", "6-bit scalefactor\n0 or 2-15 bits"),
           ("Bitstream writer", "header 20 B\n+ frames"),
           (".bin file", "size x 8 / time\n= real bit rate")]
    for i, (x, (title, sub)) in enumerate(zip(xs, enc)):
        last = i == len(xs) - 1
        _box(ax, x, ye, w, h, title, sub, edge=TEXT if last else GRID, lw=1.6 if last else 1.2, bold=last)
    for a, b in zip(xs[:-1], xs[1:]):
        _arrow(ax, (a + w / 2 + GAP, ye), (b - w / 2 - GAP, ye))

    # PAM under MDCT: frames go in, the SMR of each band goes to the bit allocation.
    xp, wp = xs[2], 0.27
    _box(ax, xp, yp, wp, h, "PAM: baseline or improved",
         "the only part that is different\nbetween the two models", edge=ORANGE, fill="#fdf0ea", lw=1.8)
    _line(ax, (xs[1], ye - h / 2 - GAP), (xs[1], yp))
    _arrow(ax, (xs[1], yp), (xp - wp / 2 - GAP, yp))
    _line(ax, (xp + wp / 2 + GAP, yp), (xs[3], yp), color=ORANGE)
    _arrow(ax, (xs[3], yp), (xs[3], ye - h / 2 - GAP), color=ORANGE)
    ax.text(xs[3] + 0.012, (yp + ye - h / 2) / 2, "SMR of\n49 bands", fontsize=8.5, color=ORANGE,
            ha="left", va="center")

    # The file is the only link between the two sides.
    _arrow(ax, (xs[-1], ye - h / 2 - GAP), (xs[-1], yd + h / 2 + GAP))
    ax.text(xs[-1] - 0.012, (ye - h / 2 + 0.285) / 2, "only the file\ngoes to the decoder",
            fontsize=8.5, color=TEXT_2, ha="right", va="center")

    # Decoder row, right to left under the encoder.
    wd = 0.2
    xd = [xs[-1] - i * 0.32 for i in range(5)]
    dec = [(".bin file", ""), ("Bitstream reader", "codes, scalefactors,\nvalues"),
           ("Dequantize", "values x step size"),
           ("IMDCT + overlap-add", "TDAC cancels the\ntime aliasing"),
           ("Output WAV", "same length as input\nno delay")]
    widths = [w] + [wd] * 4
    for i, (x, (title, sub)) in enumerate(zip(xd, dec)):
        first = i == 0
        _box(ax, x, yd, widths[i], h, title, sub, edge=TEXT if first else GRID,
             lw=1.6 if first else 1.2, bold=first)
    for i in range(len(xd) - 1):
        _arrow(ax, (xd[i] - widths[i] / 2 - GAP, yd), (xd[i + 1] + widths[i + 1] / 2 + GAP, yd))
    return save(fig, name)


FIGS = {"reconstruction": plot_reconstruction, "spectrogram": plot_spectrograms,
        "diagram": plot_system_diagram}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Make the three report figures.")
    parser.add_argument("--only", choices=sorted(FIGS), help="make only this figure")
    args = parser.parse_args(argv)
    for key, fn in FIGS.items():
        if args.only in (None, key):
            fn()


if __name__ == "__main__":
    main()
