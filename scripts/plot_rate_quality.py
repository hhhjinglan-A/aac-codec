"""Draw bit-rate vs quality curves, one figure per audio file.

Reads results/results.csv (from run_all.py). If results/visqol.csv exists
(from scripts/visqol_eval.m in MATLAB), a ViSQOL panel is added.

Run:
    .venv/bin/python scripts/plot_rate_quality.py
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

SOURCES = ["speech", "harpsichord", "castanets"]
HELD_OUT = "castanets"
RATES = [32, 48, 64, 96, 128, 160]

SURFACE, TEXT, TEXT_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
STYLE = {   # model: (label, color, marker, line style)
    "baseline": ("Mine: baseline PAM", "#2a78d6", "o", "-"),
    "improved": ("Mine: improved PAM", "#eb6834", "s", "-"),
    "aac": ("Anchor: ffmpeg AAC", "#1baf7a", "^", "--"),
    "opus": ("Anchor: libopus", "#eda100", "D", "--"),
}
PANELS = [   # column, title
    ("snr_db", "SNR (dB), higher is better"),
    ("segsnr_db", "Segmental SNR (dB), higher is better"),
    ("lsd_db", "Log-spectral distance (dB), lower is better"),
]


def read_rows():
    with open(RESULTS / "results.csv") as f:
        rows = list(csv.DictReader(f))
    visqol = {}
    path = RESULTS / "visqol.csv"
    if path.exists():
        with open(path) as f:
            visqol = {r["test_wav"]: float(r["visqol_mos"]) for r in csv.DictReader(f)
                      if r.get("visqol_mos") not in (None, "", "NaN")}
    for r in rows:
        r["actual_kbps"] = float(r["actual_kbps"])
        for col, _ in PANELS:
            r[col] = float(r[col])
        r["visqol_mos"] = visqol.get(r["test_wav"])
    return rows, bool(visqol)


def style_axis(ax):
    ax.set_facecolor(SURFACE)
    ax.grid(True, color=GRID, lw=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2)


def plot_source(rows, source, panels):
    ncols = len(panels)
    fig, axes = plt.subplots(1, ncols, figsize=(4.6 * ncols, 4.4), facecolor=SURFACE)
    for ax, (col, title) in zip(axes, panels):
        for model, (label, color, marker, ls) in STYLE.items():
            pts = sorted((r["actual_kbps"], r[col]) for r in rows
                         if r["source"] == source and r["model"] == model and r[col] is not None)
            if pts:
                xs, ys = zip(*pts)
                ax.plot(xs, ys, color=color, marker=marker, ls=ls, lw=2, ms=7,
                        mec=SURFACE, mew=1, label=label)
        style_axis(ax)
        ax.set_title(title, color=TEXT, fontsize=10, loc="left")
        ax.set_xlabel("Actual bit rate (kb/s)", color=TEXT_2)
        ax.set_xticks(RATES)
    handles, labels = axes[0].get_legend_handles_labels()
    leg = fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(0.01, 0.93),
                     ncol=4, frameon=False, fontsize=9)
    for t in leg.get_texts():
        t.set_color(TEXT)
    name = source + (" (held-out test file)" if source == HELD_OUT else "")
    fig.suptitle(f"{name}: bit rate vs quality", x=0.01, y=0.99, ha="left",
                 color=TEXT, fontsize=12)
    fig.tight_layout(rect=(0, 0.04, 1, 0.88))
    fig.text(0.01, 0.01, "Anchors (dashed) are ffmpeg encoders, shown only for comparison. "
             "Actual rate = file size x 8 / duration.", fontsize=8, color=TEXT_2)
    out = FIGURES / f"rate_quality_{source}.png"
    fig.savefig(out, dpi=150, facecolor=SURFACE)
    plt.close(fig)
    return out


def main():
    rows, has_visqol = read_rows()
    panels = PANELS + ([("visqol_mos", "ViSQOL MOS, higher is better")] if has_visqol else [])
    FIGURES.mkdir(exist_ok=True)
    for source in SOURCES:
        print(f"Saved {plot_source(rows, source, panels).relative_to(ROOT)}")
    if not has_visqol:
        print("No results/visqol.csv yet: run scripts/visqol_eval.m in MATLAB, then run this again.")


if __name__ == "__main__":
    main()
