"""Make the data for the demo page docs/index.html (for GitHub Pages).

The page lets you pick a file and a bit rate, switch between the original,
my codec with the baseline PAM, my codec with the improved PAM and the
ffmpeg AAC anchor while it plays, and see for the current frame:
  - the input spectrum,
  - the masking curve of both PAMs (and the threshold of hearing),
  - the bits per coefficient that each band really got in the .bin file.

Two kinds of files are written. Both are JavaScript files that set a global
variable, because a page opened straight from the disk (file://) can load
<script> files but can not read other files.

  docs/data/meta.js, docs/data/<source>.js   (small, IN git)
      Frequency points, band edges, results (rate, ViSQOL), and for every
      frame: spectrum and masking curves (0.5 dB steps), bit allocation.
  docs/audio/<source>_<rate>k.js   (IN git, published)
      The decoded outputs (my codec with both PAMs, and the AAC anchor) as
      16-bit samples in base64 text.
  docs/audio/<source>_original.js   (NOT in git, see .gitignore)
      The original EBU SQAM excerpt. It is not published, so on the public
      page the Original button is off. Without any audio files the page
      still shows the pictures.

No time stamps are written into docs/data/, so running this script again
gives the same files.

Run:
    .venv/bin/python scripts/make_demo.py             # data + audio
    .venv/bin/python scripts/make_demo.py --no-audio  # data only
"""

import argparse
import base64
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import make_abx  # noqa: E402
import run_all  # noqa: E402
from codec import mdct, pam_baseline, pam_improved  # noqa: E402
from codec.bands import BAND_EDGES, BIN_HZ  # noqa: E402
from codec.bitstream import BitReader, read_frame, read_header  # noqa: E402
from codec.constants import FS, HOP, NUM_COEFFS  # noqa: E402

SOURCES = run_all.SOURCES
RATES = run_all.RATES
MODELS = run_all.MODELS                      # ["baseline", "improved"]
PAMS = {"baseline": pam_baseline, "improved": pam_improved}
ANCHOR = "aac"                               # the anchor the page can play

DATA_DIR = ROOT / "docs" / "data"
AUDIO_DIR = ROOT / "docs" / "audio"
FORMAT = "aac-codec-demo-v1"

# Curves are stored as one byte per value: db = DB_MIN + byte * DB_STEP.
DB_MIN = -20.0
DB_STEP = 0.5                                # so the range is -20 .. 107.5 dB SPL
FREQ_POINTS = 280                            # log-spaced points before merging (about 170 groups)


# ---- Frequency groups ------------------------------------------------------------

def freq_groups(points=FREQ_POINTS):
    """Groups of FFT bins, about evenly spaced on a log frequency axis.

    Low bins are kept one by one; high bins are merged, because a screen
    can not show 1024 points on a log axis anyway. Bin 0 (0 Hz) is left out.
    Returns (lo, hi): group g is bins lo[g] .. hi[g]-1. Together they cover
    bins 1 .. 1023 with no gap.
    """
    edges = np.unique(np.rint(np.geomspace(1, NUM_COEFFS, points)).astype(int))
    return edges[:-1], edges[1:]


def group_freqs_hz(lo, hi):
    """One frequency for each group (geometric middle of its first and last bin)."""
    f = pam_baseline.FREQS_HZ
    return np.sqrt(f[lo] * f[hi - 1])


def group_max_db(db, lo):
    """Largest dB value in each group (keeps the peaks). (..., 1024) -> (..., G)."""
    return np.maximum.reduceat(db[..., :NUM_COEFFS], lo, axis=-1)


def group_mean_db(db, lo):
    """Mean power of each group, in dB. (..., 1024) -> (..., G)."""
    p = 10.0 ** (np.asarray(db, dtype=np.float64) / 10.0)
    count = np.diff(np.append(lo, NUM_COEFFS))
    return 10.0 * np.log10(np.add.reduceat(p, lo, axis=-1) / count)


# ---- Encoding for the page -------------------------------------------------------

def db_to_bytes(db):
    """dB values -> uint8 with 0.5 dB steps, clipped to DB_MIN .. DB_MIN + 255 * DB_STEP."""
    q = np.rint((np.asarray(db, dtype=np.float64) - DB_MIN) / DB_STEP)
    return np.clip(q, 0, 255).astype(np.uint8)


def bytes_to_db(b):
    """The inverse of db_to_bytes (used by the tests)."""
    return DB_MIN + np.asarray(b, dtype=np.float64) * DB_STEP


def b64(array):
    """Raw bytes of a uint8 array as base64 text."""
    return base64.b64encode(np.ascontiguousarray(array, dtype=np.uint8).tobytes()).decode("ascii")


# ---- Reading the results -----------------------------------------------------------

def read_allocation(bin_path):
    """Bits per coefficient of every band and frame, from a .bin file.

    Returns (bits, header): bits has shape (num_frames, 49), values 0, 2..15.
    """
    reader = BitReader(Path(bin_path).read_bytes())
    header = read_header(reader)
    bits = np.array([read_frame(reader)[0] for _ in range(header.num_frames)], dtype=np.uint8)
    return bits, header


def visqol(row):
    v = row.get(run_all.VISQOL_COL)
    return None if v in (None, "") else round(float(v), 3)


def result_rows(rows, source):
    """{(model, kbps): row} for one source: my two models and the AAC anchor."""
    return {(r["model"], r["target_kbps"]): r for r in rows
            if r["source"] == source and r["model"] in (*MODELS, ANCHOR)}


def pam_curves(x):
    """Run both PAMs on every frame of x.

    Returns (spectrum, thr_baseline, thr_improved), each (num_frames, 1024) in dB SPL.
    The frames are the same frames that the encoder uses.
    """
    frames = mdct.frame_signal(x)
    spec = np.empty((len(frames), NUM_COEFFS))
    thr = {m: np.empty((len(frames), NUM_COEFFS)) for m in MODELS}
    for t, frame in enumerate(frames):
        for m in MODELS:
            res = PAMS[m].analyze(frame)
            thr[m][t] = res.threshold_db
        spec[t] = res.spectrum_db            # the same for both models
    return spec, thr["baseline"], thr["improved"]


# ---- Building the files --------------------------------------------------------

def build_meta(rows, lo, hi):
    """Data that is the same for every source."""
    info = run_all.load_run_info()
    return {
        "format": FORMAT,
        "sample_rate": FS,
        "hop": HOP,
        "db_min": DB_MIN,
        "db_step": DB_STEP,
        "freqs_hz": [round(float(f), 2) for f in group_freqs_hz(lo, hi)],
        "ath_db": [round(float(v), 2) for v in group_mean_db(pam_baseline.ATH_DB, lo)],
        "band_edges_hz": [round(float(e * BIN_HZ), 4) for e in BAND_EDGES],
        "band_width": [int(w) for w in np.diff(BAND_EDGES)],
        "sources": [{"id": s, "held_out": s == run_all.HELD_OUT} for s in SOURCES],
        "rates": RATES,
        "models": MODELS,
        "anchor": ANCHOR,
        "anchor_rates": run_all.ANCHOR_RATES,
        "pam_freeze": info.get("pam_freeze"),
    }


def build_source(source, rows, lo, root=ROOT):
    """Data for one source: curves for every frame, allocation for every rate."""
    x, fs = sf.read(str(root / "audio_in" / f"{source}.wav"), dtype="float64")
    if fs != FS or x.ndim != 1:
        raise ValueError(f"{source}: need {FS} Hz mono")
    spec, thr_b, thr_i = pam_curves(x)
    num_frames = len(spec)
    found = result_rows(rows, source)
    # Level of each frame (RMS in dBFS) for the time line picture.
    level = 10.0 * np.log10(np.mean(mdct.frame_signal(x) ** 2, axis=1) + 1e-10)

    alloc, results = {}, {}
    for kbps in RATES:
        key = f"{kbps}"
        alloc[key], results[key] = {}, {}
        for m in MODELS:
            row = found.get((m, kbps))
            if row is None:
                raise ValueError(f"no result row for {source} {m} {kbps} kb/s")
            bits, header = read_allocation(root / row["encoded_file"])
            if header.num_frames != num_frames or header.model_id != PAMS[m].MODEL_ID:
                raise ValueError(f"{row['encoded_file']}: frames or model id do not match")
            alloc[key][m] = b64(bits)
            results[key][m] = {"actual_kbps": round(float(row["actual_kbps"]), 2),
                               "visqol": visqol(row)}
        row = found.get((ANCHOR, kbps))
        if row is not None:
            results[key][ANCHOR] = {"actual_kbps": round(float(row["actual_kbps"]), 2),
                                    "visqol": visqol(row)}
    return {
        "id": source,
        "num_samples": int(len(x)),
        "num_frames": int(num_frames),
        "level_dbfs": [round(float(v), 1) for v in level],
        "spectrum": b64(db_to_bytes(group_max_db(spec, lo))),
        "threshold": {"baseline": b64(db_to_bytes(group_mean_db(thr_b, lo))),
                      "improved": b64(db_to_bytes(group_mean_db(thr_i, lo)))},
        "alloc": alloc,
        "results": results,
    }


def audio_entries(source, rows, root=ROOT):
    """{file stem: {version: base64 int16}} for one source.

    '<source>_original' has the input; '<source>_<rate>k' has baseline,
    improved and (at the anchor rates) aac.
    """
    found = result_rows(rows, source)
    out = {f"{source}_original": {"original": make_abx.pcm16_to_base64(
        make_abx.read_pcm16(root / "audio_in" / f"{source}.wav"))}}
    for kbps in RATES:
        entry = {}
        for m in (*MODELS, ANCHOR):
            row = found.get((m, kbps))
            if row is not None:
                entry[m] = make_abx.pcm16_to_base64(make_abx.read_pcm16(root / row["test_wav"]))
        out[f"{source}_{kbps}k"] = entry
    return out


def write_js(path, variable, key, obj):
    """Write one file that stores obj in window[variable][key] (or window[variable])."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, separators=(",", ":"))
    head = "// Made by scripts/make_demo.py. Do not edit.\n"
    if key is None:
        body = f"window.{variable} = {text};\n"
    else:
        body = (f"window.{variable} = window.{variable} || {{}};\n"
                f"window.{variable}[{json.dumps(key)}] = {text};\n")
    path.write_text(head + body)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Make the data for docs/index.html.")
    parser.add_argument("--no-audio", action="store_true", help="do not write docs/audio/")
    args = parser.parse_args(argv)

    rows = run_all.read_results()
    lo, hi = freq_groups()
    write_js(DATA_DIR / "meta.js", "DEMO_META", None, build_meta(rows, lo, hi))
    print(f"docs/data/meta.js: {len(lo)} frequency points")
    for source in SOURCES:
        data = build_source(source, rows, lo)
        path = DATA_DIR / f"{source}.js"
        write_js(path, "DEMO_DATA", source, data)
        print(f"{path.relative_to(ROOT)}: {data['num_frames']} frames, "
              f"{path.stat().st_size / 1e6:.2f} MB")
        if not args.no_audio:
            total = 0
            for stem, entry in audio_entries(source, rows).items():
                p = AUDIO_DIR / f"{stem}.js"
                write_js(p, "DEMO_AUDIO", stem, entry)
                total += p.stat().st_size
            print(f"  docs/audio/{source}_*.js: {total / 1e6:.1f} MB (not in git)")
    print("Open docs/index.html in a browser.")


if __name__ == "__main__":
    main()
