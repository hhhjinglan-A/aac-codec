"""Compare the improved PAM with the baseline PAM, file by file and rate by rate.

Reads results/results.csv (with the ViSQOL column from add_visqol.py) and
the .bin files in out/. Writes:

- results/pam_comparison.md: improved - baseline for every measure,
  a label for each ViSQOL difference, whether SNR and ViSQOL agree,
  the rules written in results/hypothesis.md (checked by code), and
  a "why" section: SMR change, where the bits went (from the allocation
  codes in the .bin files), and where the error changed (by frequency
  region, and in quiet vs loud segments).
- figures/pam_difference.png: the same differences as bar charts.

This script only reads results. It calls the two PAMs only to read their
SMR; it does not change them.

Run (add_visqol.py also runs it):
    .venv/bin/python scripts/compare_pams.py
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import metrics  # noqa: E402
import run_all  # noqa: E402
from codec import mdct, pam_baseline, pam_improved  # noqa: E402
from codec.bands import BAND_HI_HZ, BAND_LO_HZ, BAND_WIDTH, band_sum  # noqa: E402
from codec.bitstream import BitReader, read_frame, read_header  # noqa: E402

SOURCES = run_all.SOURCES
RATES = run_all.RATES
LOW_RATES = [32, 48, 64]          # "low bit rates (32 - 64 kb/s)" in hypothesis.md
VISQOL = run_all.VISQOL_COL

# A ViSQOL difference below 0.1 MOS is "small, may not be noticeable".
VISQOL_SMALL = 0.1
# My own choice (not in hypothesis.md): an SNR or LSD difference below 0.5 dB
# is "about the same". It is only used to say if SNR and ViSQOL agree.
DB_SMALL = 0.5
# Bits in bands that start at or above this frequency count as "high" bits.
HIGH_HZ = 5000
# Frequency regions for the "why" section (Hz, low <= f < high).
REGIONS_HZ = [(0, 2000), (2000, 5000), (5000, 10000), (10000, 16000)]
REGION_NAMES = " / ".join(f"{lo / 1000:g}-{hi / 1000:g}" for lo, hi in REGIONS_HZ) + " kHz"

OUT_MD = ROOT / "results" / "pam_comparison.md"
OUT_FIG = ROOT / "figures" / "pam_difference.png"

SURFACE, TEXT, TEXT_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
BETTER, WORSE, SMALL = "#2a78d6", "#e34948", "#b3b2ac"   # blue / red / gray


# ---- Labels and rules ----------------------------------------------------------

def label(diff, small):
    """'better', 'worse' or 'small' for one difference (improved - baseline).

    diff must already be signed so that > 0 means improved is better.
    """
    if abs(diff) < small:
        return "small"
    return "better" if diff > 0 else "worse"


def agreement(snr_label, visqol_label):
    """Do SNR and ViSQOL tell the same story?

    'agree'    - same label;
    'OPPOSITE' - one says better, the other says worse;
    'differ'   - one sees a clear change, the other does not.
    """
    if snr_label == visqol_label:
        return "agree"
    if "small" in (snr_label, visqol_label):
        return "differ"
    return "OPPOSITE"


def hypothesis_checks(dv):
    """Check the rules written in results/hypothesis.md before ViSQOL was run.

    dv[source][rate] = ViSQOL(improved) - ViSQOL(baseline).
    Returns a list of (point, rule, what we got, supported: bool).
    """
    harp = [dv["harpsichord"][k] for k in LOW_RATES]
    speech = [dv["speech"][k] for k in LOW_RATES]
    cast = [dv["castanets"][k] for k in RATES]
    n_speech = sum(d >= 0 for d in speech)
    n_cast = sum(abs(d) < VISQOL_SMALL for d in cast)
    fmt = ", ".join
    return [
        ("2 (harpsichord, low rates)",
         "improved > baseline at 32, 48 and 64 kb/s",
         fmt(f"{k}k: {d:+.3f}" for k, d in zip(LOW_RATES, harp)),
         all(d > 0 for d in harp)),
        ("3 (speech, a little better)",
         "improved >= baseline at most low rates (at least 2 of 32, 48, 64 kb/s)",
         fmt(f"{k}k: {d:+.3f}" for k, d in zip(LOW_RATES, speech)) + f" -> {n_speech} of 3",
         n_speech >= 2),
        ("4 (castanets, small effect)",
         f"abs(improved - baseline) < {VISQOL_SMALL} at every rate",
         f"{n_cast} of {len(RATES)} rates; largest abs difference "
         f"{max(abs(d) for d in cast):.3f}",
         n_cast == len(RATES)),
    ]


# ---- Where the bits went --------------------------------------------------------

def region_bands(lo, hi):
    """Bool mask (49,): bands whose low edge is in [lo, hi) Hz."""
    return (BAND_LO_HZ >= lo) & (BAND_LO_HZ < hi)


def bit_stats(bin_path):
    """Read the bit allocation of every frame from a .bin file.

    Returns a dict:
    - high_share: % of the value bits (bits x band width) that go to bands
      starting at or above HIGH_HZ;
    - region_share: the same % for each region in REGIONS_HZ;
    - bandwidth: median over frames of the top edge (Hz) of the highest
      band that has bits. Silent frames (no bits) are left out.
    """
    reader = BitReader(Path(bin_path).read_bytes())
    header = read_header(reader)
    alloc = np.array([read_frame(reader)[0] for _ in range(header.num_frames)])
    value_bits = alloc * BAND_WIDTH
    total = max(1, value_bits.sum())
    used = alloc[alloc.any(axis=1)]
    top = BAND_HI_HZ[[int(np.flatnonzero(a).max()) for a in used]] if used.size else [0.0]
    return {
        "high_share": float(100 * value_bits[:, BAND_LO_HZ >= HIGH_HZ].sum() / total),
        "region_share": [float(100 * value_bits[:, region_bands(lo, hi)].sum() / total)
                         for lo, hi in REGIONS_HZ],
        "bandwidth": float(np.median(top)),
    }


# ---- Why: SMR, energy, error by region -----------------------------------------

def energy_share(x):
    """% of the MDCT energy of signal x in each region of REGIONS_HZ."""
    e = band_sum(mdct.mdct_analysis(x) ** 2)
    return [float(100 * e[:, region_bands(lo, hi)].sum() / e.sum()) for lo, hi in REGIONS_HZ]


def smr_change(x):
    """Mean SMR (dB), improved minus baseline, in each region of REGIONS_HZ.

    Uses the same 2048-sample frames as the codec, only frames with sound.
    The PAMs are only called here, not changed.
    """
    frames = mdct.frame_signal(x)
    frames = frames[np.sqrt(np.mean(frames ** 2, axis=1)) >= metrics.SILENCE_RMS]
    base = np.array([pam_baseline.analyze(f).smr_db for f in frames])
    impr = np.array([pam_improved.analyze(f).smr_db for f in frames])
    return [float(np.mean(impr[:, m] - base[:, m]))
            for m in (region_bands(lo, hi) for lo, hi in REGIONS_HZ)]


def quiet_loud_segsnr_change(ref, base, impr):
    """segSNR change (improved - baseline, dB) in the quiet and loud halves.

    Segments are split at the median RMS of the original, so both models
    use the same segments. Returns (quiet, loud, % of the energy in the
    quiet half).
    """
    sb, rms = metrics.segment_snrs_db(ref, base)
    si, _ = metrics.segment_snrs_db(ref, impr)
    quiet = rms < np.median(rms)
    return (float(np.mean(si[quiet] - sb[quiet])), float(np.mean(si[~quiet] - sb[~quiet])),
            float(100 * np.sum(rms[quiet] ** 2) / np.sum(rms ** 2)))


def why(mine):
    """Data for the "why" section. mine = {(source, model, rate): row}."""
    per_file, per_rate = {}, {}
    for s in SOURCES:
        ref = sf.read(str(run_all.AUDIO_IN / f"{s}.wav"), dtype="float64")[0]
        per_file[s] = {"energy": energy_share(ref), "smr": smr_change(ref)}
        for k in LOW_RATES:
            b, i = mine[(s, "baseline", k)], mine[(s, "improved", k)]
            yb = sf.read(str(ROOT / b["test_wav"]), dtype="float64")[0]
            yi = sf.read(str(ROOT / i["test_wav"]), dtype="float64")[0]
            per_rate[(s, k)] = {
                "lsd_drop": [metrics.log_spectral_distance_db(ref, yb, band)
                             - metrics.log_spectral_distance_db(ref, yi, band)
                             for band in REGIONS_HZ],
                "quiet_loud": quiet_loud_segsnr_change(ref, yb, yi),
            }
    return per_file, per_rate


# ---- Table ---------------------------------------------------------------------

def mine_rows(rows):
    """{(source, model, rate): row} for my codec only."""
    return {(r["source"], r["model"], r["target_kbps"]): r for r in rows if r["kind"] == "mine"}


def pairs(mine):
    """{(source, rate): {measure: improved - baseline, ...}} for my codec."""
    out = {}
    for s in SOURCES:
        for k in RATES:
            b, i = mine[(s, "baseline", k)], mine[(s, "improved", k)]
            if b[VISQOL] is None or i[VISQOL] is None:
                raise SystemExit("No ViSQOL scores in results.csv: run scripts/add_visqol.py.")
            d = {
                "visqol": i[VISQOL] - b[VISQOL],
                "snr": i["snr_db"] - b["snr_db"],
                "segsnr": i["segsnr_db"] - b["segsnr_db"],
                "lsd_drop": b["lsd_db"] - i["lsd_db"],     # > 0: improved is better
                "visqol_base": b[VISQOL], "visqol_impr": i[VISQOL],
            }
            d["visqol_label"] = label(d["visqol"], VISQOL_SMALL)
            d["snr_label"] = label(d["snr"], DB_SMALL)
            d["lsd_label"] = label(d["lsd_drop"], DB_SMALL)
            d["agree"] = agreement(d["snr_label"], d["visqol_label"])
            d["bits_base"] = bit_stats(ROOT / b["encoded_file"])
            d["bits_impr"] = bit_stats(ROOT / i["encoded_file"])
            out[(s, k)] = d
    return out


VISQOL_TEXT = {"better": "**better**", "worse": "**worse**",
               "small": "small, may not be noticeable"}


def fmt_list(values, spec="+.2f"):
    return " / ".join(f"{v:{spec}}" for v in values)


def write_md(diffs, checks, info, per_file, per_rate):
    lines = [
        "# Improved PAM vs baseline PAM",
        "",
        "Made by `scripts/compare_pams.py` from `results/results.csv` and the `.bin` files.",
        "All numbers are **improved minus baseline**, same file, same target rate, same codec.",
        "",
        f"- ViSQOL (main measure): **better** / **worse** if the difference is at least "
        f"{VISQOL_SMALL} MOS; below {VISQOL_SMALL} it is marked *small, may not be noticeable*.",
        f"- SNR and LSD: a difference below {DB_SMALL} dB counts as *about the same* "
        "(my own limit, only used for the SNR vs ViSQOL column).",
        "- LSD is shown as *baseline - improved*, so a positive number means the improved "
        "PAM is better here too.",
        "- SNR vs ViSQOL: *agree* = same answer; *differ* = one sees a clear change, the "
        "other does not; *OPPOSITE* = one says better, the other says worse.",
        f"- Bits >= {HIGH_HZ / 1000:.0f} kHz = share of the value bits in bands that start at "
        f"or above {HIGH_HZ / 1000:.0f} kHz. Bandwidth = median top edge of the highest band "
        "that has bits (read from the allocation codes in the `.bin` files).",
        f"- PAM frozen at `{info['pam_freeze']}` (tag `pam-freeze`); "
        + ("**the PAM changed after the tag**." if info["pam_changed_after_freeze"]
           else "the PAM was not changed after the tag."),
        "",
        "## Rules written before ViSQOL was run (`results/hypothesis.md`)",
        "",
        "| Point | Rule | Result | Supported? |",
        "|---|---|---|---|",
    ]
    for point, rule, got, ok in checks:
        lines.append(f"| {point} | {rule} | {got} | {'yes' if ok else '**no**'} |")
    lines.append("")
    for s in SOURCES:
        title = f"## {s}" + (" (held-out test file)" if s == run_all.HELD_OUT else "")
        lines += [title, "",
                  "| Target | ViSQOL base -> impr | ViSQOL diff | ViSQOL says | SNR diff (dB) "
                  "| segSNR diff (dB) | LSD drop (dB) | SNR vs ViSQOL "
                  f"| Bits >= {HIGH_HZ / 1000:.0f} kHz base -> impr "
                  "| Bandwidth base -> impr |",
                  "|---" * 10 + "|"]
        for k in RATES:
            d = diffs[(s, k)]
            hb, bwb = d["bits_base"]["high_share"], d["bits_base"]["bandwidth"]
            hi, bwi = d["bits_impr"]["high_share"], d["bits_impr"]["bandwidth"]
            agree = d["agree"] if d["agree"] == "agree" else f"**{d['agree']}**"
            lines.append(
                f"| {k} | {d['visqol_base']:.3f} -> {d['visqol_impr']:.3f} | {d['visqol']:+.3f} "
                f"| {VISQOL_TEXT[d['visqol_label']]} | {d['snr']:+.2f} | {d['segsnr']:+.2f} "
                f"| {d['lsd_drop']:+.2f} | {agree} | {hb:.1f} % -> {hi:.1f} % "
                f"| {bwb / 1000:.1f} -> {bwi / 1000:.1f} kHz |")
        lines.append("")
    lines += [
        "## Why: where the differences come from",
        "",
        "Same codec and same bit budget, so the PAM can only change *which bands get the "
        "bits*. A lower SMR means the PAM allows more noise in that band.",
        "",
        f"### A. Signal energy and SMR change by region ({REGION_NAMES})",
        "",
        "Energy = share of the MDCT energy of the original. SMR change = mean SMR of the "
        "improved PAM minus the baseline PAM, over all frames with sound (dB).",
        "",
        "| File | Energy share (%) | SMR change (dB) |",
        "|---|---|---|",
    ]
    for s in SOURCES:
        lines.append(f"| {s} | {fmt_list(per_file[s]['energy'], '.1f')} "
                     f"| {fmt_list(per_file[s]['smr'])} |")
    lines += [
        "",
        f"### B. Where the bits went and where the error changed (low rates, {REGION_NAMES})",
        "",
        "- Bit share change = improved minus baseline, in percentage points of the value bits.",
        "- LSD drop = baseline LSD - improved LSD in that region (dB); > 0 means improved "
        "is better there.",
        "- segSNR change in the quiet half and the loud half of the segments (split at the "
        "median level of the original; the same segments for both models).",
        "",
        "| File | Target | Bit share change (points) | LSD drop (dB) "
        "| segSNR change quiet / loud half (dB) | Energy in quiet half |",
        "|---|---|---|---|---|---|",
    ]
    for s in SOURCES:
        for k in LOW_RATES:
            d, w = diffs[(s, k)], per_rate[(s, k)]
            share = [i - b for i, b in zip(d["bits_impr"]["region_share"],
                                           d["bits_base"]["region_share"])]
            quiet, loud, quiet_energy = w["quiet_loud"]
            lines.append(f"| {s} | {k} | {fmt_list(share, '+.1f')} | {fmt_list(w['lsd_drop'])} "
                         f"| {quiet:+.2f} / {loud:+.2f} | {quiet_energy:.1f} % |")
    lines.append("")
    OUT_MD.write_text("\n".join(lines))


# ---- Figure --------------------------------------------------------------------

ROWS = [   # key, label key, y label, small limit
    ("visqol", "visqol_label", "ViSQOL diff (MOS)", VISQOL_SMALL),
    ("snr", "snr_label", "SNR diff (dB)", DB_SMALL),
    ("lsd_drop", "lsd_label", "LSD drop (dB)", DB_SMALL),
]
COLOR = {"better": BETTER, "worse": WORSE, "small": SMALL}


def plot(diffs):
    fig, axes = plt.subplots(len(ROWS), len(SOURCES), figsize=(12, 8.2), sharey="row",
                             facecolor=SURFACE)
    x = np.arange(len(RATES))
    for row, (key, lab, ylabel, small) in enumerate(ROWS):
        for col, s in enumerate(SOURCES):
            ax = axes[row, col]
            ax.set_facecolor(SURFACE)
            ax.axhspan(-small, small, color=GRID, alpha=0.6, lw=0, zorder=0)
            ax.axhline(0, color=TEXT_2, lw=0.8, zorder=1)
            vals = [diffs[(s, k)][key] for k in RATES]
            cols = [COLOR[diffs[(s, k)][lab]] for k in RATES]
            ax.bar(x, vals, width=0.6, color=cols, edgecolor=SURFACE, lw=2, zorder=2)
            ax.set_xticks(x, [str(k) for k in RATES])
            ax.grid(True, axis="y", color=GRID, lw=0.8, zorder=0)
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            for side in ("left", "bottom"):
                ax.spines[side].set_color(GRID)
            ax.tick_params(colors=TEXT_2)
            if row == 0:
                name = s + (" (held-out)" if s == run_all.HELD_OUT else "")
                ax.set_title(name, color=TEXT, fontsize=11, loc="left")
            if col == 0:
                ax.set_ylabel(ylabel, color=TEXT_2)
            if row == len(ROWS) - 1:
                ax.set_xlabel("Target bit rate (kb/s)", color=TEXT_2)
    handles = [Patch(color=BETTER, label="improved PAM is better"),
               Patch(color=WORSE, label="improved PAM is worse"),
               Patch(color=SMALL, label=f"small difference (gray band: < {VISQOL_SMALL} MOS "
                                        f"or < {DB_SMALL} dB)")]
    leg = fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.01, 0.95), ncol=3,
                     frameon=False, fontsize=9)
    for t in leg.get_texts():
        t.set_color(TEXT)
    fig.suptitle("Improved PAM minus baseline PAM (above 0 = improved is better)",
                 x=0.01, y=0.99, ha="left", color=TEXT, fontsize=12)
    fig.tight_layout(rect=(0, 0.03, 1, 0.92))
    fig.text(0.01, 0.01, "LSD drop = baseline LSD - improved LSD. ViSQOL is the main measure; "
             "SNR and LSD are supporting measures.", fontsize=8, color=TEXT_2)
    fig.savefig(OUT_FIG, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def main():
    rows = run_all.read_results()
    info = run_all.load_run_info()
    mine = mine_rows(rows)
    diffs = pairs(mine)
    dv = {s: {k: diffs[(s, k)]["visqol"] for k in RATES} for s in SOURCES}
    checks = hypothesis_checks(dv)
    per_file, per_rate = why(mine)
    write_md(diffs, checks, info, per_file, per_rate)
    plot(diffs)
    print(f"Saved {OUT_MD.relative_to(ROOT)} and {OUT_FIG.relative_to(ROOT)}")
    for point, _, got, ok in checks:
        print(f"  point {point}: {'supported' if ok else 'NOT supported'} ({got})")


if __name__ == "__main__":
    main()
