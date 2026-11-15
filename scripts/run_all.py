"""Run the whole comparison: 2 PAMs x 3 files x 6 bit rates, plus anchors.

1. My codec: encode.py + decode.py (each in its own process) for
   models [baseline, improved], files [speech, harpsichord, castanets],
   rates [32, 48, 64, 96, 128, 160] kb/s.
2. Anchors (ONLY for comparison, NOT part of my codec): ffmpeg's native
   AAC encoder and libopus at 64 / 96 / 128 kb/s. They are decoded to
   48 kHz mono, and their encoder delay is removed with cross-correlation.
3. Every output is checked: same length as the original, no delay,
   no gain (nothing is normalized). RMS level change and clipping are
   reported too.
4. Measures: SNR, segmental SNR, log-spectral distance, SNR below 16 kHz.
   ViSQOL is computed later in MATLAB (scripts/visqol_eval.m), and
   scripts/add_visqol.py then adds it to the tables and plots.
5. Tables: results/results.csv and results/results.md.
   results/run_info.json keeps the PAM freeze commit and the ffmpeg version.
6. Plots: figures/rate_quality_<file>.png (scripts/plot_rate_quality.py).

File names in out/:
    {source}_{model}_{target}k_actual{actual:.1f}k.bin / .wav
    {source}_{aac|opus}_{target}k_actual{actual:.1f}k.m4a / .opus / .wav

castanets is the held-out test file. This script runs it only when the
git tag `pam-freeze` exists, and warns if the PAM changed after the tag.

Run:
    .venv/bin/python scripts/run_all.py
"""

import csv
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import metrics  # noqa: E402
from codec.constants import FS, REFERENCE_KBPS  # noqa: E402

SOURCES = ["speech", "harpsichord", "castanets"]
HELD_OUT = "castanets"
MODELS = ["baseline", "improved"]
RATES = [32, 48, 64, 96, 128, 160]
ANCHORS = {   # name: (ffmpeg encoder options, file extension)
    "aac": (["-c:a", "aac"], "m4a"),
    "opus": (["-c:a", "libopus"], "opus"),
}
ANCHOR_RATES = [64, 96, 128]
GAIN_TOLERANCE_DB = 0.5
PAM_FILES = ["src/codec/pam_baseline.py", "src/codec/pam_improved.py"]

AUDIO_IN = ROOT / "audio_in"
OUT = ROOT / "out"
RESULTS = ROOT / "results"
RUN_INFO = RESULTS / "run_info.json"
VISQOL_CSV = RESULTS / "visqol.csv"
VISQOL_COL = "visqol_mos"
FFMPEG = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]


def run(cmd):
    done = subprocess.run(cmd, capture_output=True, cwd=ROOT)
    if done.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))}\n{done.stderr.decode(errors='replace')}")
    return done.stdout


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=ROOT)


def check_freeze():
    """Return the frozen commit. Stop if there is no pam-freeze tag."""
    tag = git("rev-parse", "--short", "pam-freeze^{commit}")
    if tag.returncode != 0:
        raise SystemExit("No git tag 'pam-freeze': freeze the PAM before running castanets.")
    changed = git("diff", "--quiet", "pam-freeze", "--", *PAM_FILES).returncode != 0
    if changed:
        print("WARNING: the PAM files changed after the pam-freeze tag. "
              "Report this if you use the castanets results.")
    return tag.stdout.strip(), changed


def actual_kbps(path, num_samples):
    """Real rate from the file size: bytes x 8 / duration."""
    return os.path.getsize(path) * 8 / (num_samples / FS) / 1000


def clear_old(prefix):
    for old in OUT.glob(f"{prefix}_actual*"):
        old.unlink()


def to_pcm16(x):
    return np.clip(np.round(x * 32768.0), -32768, 32767).astype(np.int16)


# ---- My codec ----------------------------------------------------------------

def run_mine(source, model, kbps, num_samples):
    """Encode + decode in separate processes. Returns a job record."""
    prefix = f"{source}_{model}_{kbps}k"
    clear_old(prefix)
    tmp = OUT / f"{prefix}.tmp.bin"
    run([sys.executable, str(ROOT / "encode.py"), str(AUDIO_IN / f"{source}.wav"), str(tmp),
         "--kbps", str(kbps), "--model", model])
    rate = actual_kbps(tmp, num_samples)
    stem = f"{prefix}_actual{rate:.1f}k"
    enc = OUT / f"{stem}.bin"
    tmp.rename(enc)
    wav = OUT / f"{stem}.wav"
    run([sys.executable, str(ROOT / "decode.py"), str(enc), str(wav)])
    return {"source": source, "model": model, "kind": "mine", "target_kbps": kbps,
            "encoded": enc, "wav": wav, "delay_removed": 0, "padded": 0}


# ---- Anchors (ffmpeg, comparison only) --------------------------------------

def run_anchor(source, name, kbps, ref):
    prefix = f"{source}_{name}_{kbps}k"
    clear_old(prefix)
    options, ext = ANCHORS[name]
    tmp = OUT / f"{prefix}.tmp.{ext}"
    run(FFMPEG + ["-i", str(AUDIO_IN / f"{source}.wav"), *options, "-b:a", f"{kbps}k",
                  "-ar", str(FS), "-ac", "1", str(tmp)])
    rate = actual_kbps(tmp, len(ref))
    stem = f"{prefix}_actual{rate:.1f}k"
    enc = OUT / f"{stem}.{ext}"
    tmp.rename(enc)
    raw = run(FFMPEG + ["-i", str(enc), "-f", "f32le", "-acodec", "pcm_f32le",
                        "-ac", "1", "-ar", str(FS), "-"])
    decoded = np.frombuffer(raw, dtype="<f4").astype(np.float64)
    aligned, lag, padded = metrics.align(ref, decoded)
    wav = OUT / f"{stem}.wav"
    sf.write(str(wav), to_pcm16(aligned), FS, subtype="PCM_16")   # no normalization
    return {"source": source, "model": name, "kind": "anchor", "target_kbps": kbps,
            "encoded": enc, "wav": wav, "delay_removed": lag, "padded": padded,
            "decoded_length": len(decoded)}


# ---- Checks and measures -----------------------------------------------------

def measure(job, ref):
    info = sf.info(str(job["wav"]))
    test, _ = sf.read(str(job["wav"]), dtype="float64")
    fmt_ok = info.samplerate == FS and info.channels == 1 and info.subtype == "PCM_16"
    length_ok = len(test) == len(ref)
    lag = metrics.find_lag(ref, test) if length_ok else None
    level = metrics.level_change_db(ref, test)
    gain = metrics.estimated_gain_db(ref, test)
    clipped = metrics.full_scale_samples(test)
    rate = actual_kbps(job["encoded"], len(ref))
    # The three required checks: same length, aligned (no delay), no gain.
    # The RMS level change is only reported: at low rates it is negative because
    # the codec sets coefficients to zero, which is not a gain.
    # Clipping is reported on its own; it is not hidden by any gain change.
    ok = fmt_ok and length_ok and lag == 0 and abs(gain) < GAIN_TOLERANCE_DB
    return {
        "source": job["source"], "model": job["model"], "kind": job["kind"],
        "target_kbps": job["target_kbps"], "actual_kbps": round(rate, 3),
        "file_bytes": os.path.getsize(job["encoded"]),
        "compression_ratio": round(REFERENCE_KBPS / rate, 3),
        "snr_db": round(metrics.snr_db(ref, test), 3),
        "segsnr_db": round(metrics.segmental_snr_db(ref, test), 3),
        "lsd_db": round(metrics.log_spectral_distance_db(ref, test), 3),
        "snr_lt16k_db": round(metrics.snr_below_db(ref, test), 3),
        "length_ok": length_ok, "lag_after_align": lag,
        "delay_removed": job["delay_removed"], "padded_samples": job["padded"],
        "estimated_gain_db": round(gain, 3), "level_change_db": round(level, 3),
        "full_scale_samples": clipped,
        "checks_ok": ok,
        "encoded_file": job["encoded"].relative_to(ROOT).as_posix(),
        "ref_wav": f"audio_in/{job['source']}.wav",
        "test_wav": job["wav"].relative_to(ROOT).as_posix(),
    }


# ---- Tables -----------------------------------------------------------------

MODEL_ORDER = {"baseline": 0, "improved": 1, "aac": 2, "opus": 3}
LABEL = {"baseline": "Mine: baseline PAM", "improved": "Mine: improved PAM",
         "aac": "Anchor: ffmpeg AAC", "opus": "Anchor: libopus"}


INT_COLS = {"target_kbps", "file_bytes", "lag_after_align", "delay_removed",
            "padded_samples", "full_scale_samples"}
FLOAT_COLS = {"actual_kbps", "compression_ratio", "snr_db", "segsnr_db", "lsd_db",
              "snr_lt16k_db", "estimated_gain_db", "level_change_db", VISQOL_COL}
BOOL_COLS = {"length_ok", "checks_ok"}


def write_csv(rows, path):
    """One row per output. None is written as an empty cell."""
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_results(path=RESULTS / "results.csv"):
    """Read results.csv back, with numbers as numbers and True/False as bool.

    An empty cell becomes None (for example: no ViSQOL score yet).
    """
    with open(path) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for col, value in r.items():
            if value == "":
                r[col] = None
            elif col in INT_COLS:
                r[col] = int(value)
            elif col in FLOAT_COLS:
                r[col] = float(value)
            elif col in BOOL_COLS:
                r[col] = value == "True"
    return rows


def load_run_info():
    """Read results/run_info.json (freeze commit, ffmpeg version), written by main()."""
    if not RUN_INFO.exists():
        raise SystemExit("No results/run_info.json: run scripts/run_all.py first.")
    return json.loads(RUN_INFO.read_text())


def write_md(rows, path, info):
    """Write results.md. info = run_info.json (freeze commit, ffmpeg version).

    A ViSQOL column is added when the rows have ViSQOL scores.
    """
    freeze, freeze_changed = info["pam_freeze"], info["pam_changed_after_freeze"]
    ffmpeg_version = info["ffmpeg_version"]
    has_visqol = any(r.get(VISQOL_COL) is not None for r in rows)
    visqol_note = (
        "- ViSQOL = MOS from MATLAB Audio Toolbox `visqol()` in audio mode at 48 kHz "
        "(scale 1 - 5, higher is better), from `results/visqol.csv`. It tries to predict "
        "what listeners hear, so it is the main measure for the PAM comparison."
        if has_visqol else
        "- ViSQOL: run `scripts/visqol_eval.m` in MATLAB -> `results/visqol.csv`, "
        "then `scripts/add_visqol.py`.")
    lines = [
        "# Results: baseline PAM vs improved PAM (+ anchors)",
        "",
        "- Input: 10 s, 48 kHz, mono, 16-bit. Reference rate (no compression): "
        f"{REFERENCE_KBPS:.0f} kb/s.",
        "- Actual rate = encoded file size x 8 / 10 s. For my codec this includes the "
        "header, side info and padding. For the anchors it includes the container "
        "(MP4 for AAC, Ogg for Opus).",
        "- Compression ratio = 768 / actual rate.",
        "- **Anchors are only for comparison. They are NOT part of my codec.** "
        f"Encoders: ffmpeg native AAC and libopus ({ffmpeg_version}). Their encoder "
        "delay was removed with cross-correlation; the level was not changed.",
        "- SNR / segSNR (1024-sample segments, limited to [-10, 35] dB) / LSD "
        "(log-spectral distance, 2048-point Hann, floor at the 16-bit noise level) / "
        "SNR < 16 kHz (MDCT bands below 16 kHz). Higher is better, except LSD.",
        "- Checks = same length as the original, no delay left (cross-correlation lag 0), "
        f"no gain: estimated gain <x,y>/<y,y> within +-{GAIN_TOLERANCE_DB} dB (nothing is "
        "normalized). Level = RMS change in dB, for information only: it is negative at low "
        "rates because the codec sets coefficients to zero, which is not a gain. "
        "Clip = samples at 16-bit full scale in the output (clipping is reported, not hidden).",
        visqol_note,
        f"- PAM frozen at commit `{freeze}` (git tag `pam-freeze`) before castanets was run."
        + (" **The PAM changed after the tag.**" if freeze_changed else ""),
        "",
    ]
    for source in SOURCES:
        title = f"## {source}" + (" (held-out test file)" if source == HELD_OUT else "")
        lines += [title, "",
                  "| Codec | Target | Actual (kb/s) | Bytes | Ratio | SNR (dB) | segSNR (dB) "
                  "| LSD (dB) | SNR < 16 kHz (dB) " + ("| ViSQOL (MOS) " if has_visqol else "")
                  + "| Gain (dB) | Level (dB) | Delay removed | Clip | Checks |",
                  "|---" * (15 if has_visqol else 14) + "|"]
        for r in sorted((r for r in rows if r["source"] == source),
                        key=lambda r: (MODEL_ORDER[r["model"]], r["target_kbps"])):
            lines.append(
                f"| {LABEL[r['model']]} | {r['target_kbps']} | {r['actual_kbps']:.2f} "
                f"| {r['file_bytes']} | {r['compression_ratio']:.2f} | {r['snr_db']:.2f} "
                f"| {r['segsnr_db']:.2f} | {r['lsd_db']:.2f} | {r['snr_lt16k_db']:.2f} "
                + (f"| {r[VISQOL_COL]:.3f} " if has_visqol and r.get(VISQOL_COL) is not None
                   else "| - " if has_visqol else "")
                + f"| {r['estimated_gain_db']:+.2f} | {r['level_change_db']:+.2f} "
                f"| {r['delay_removed']} | {r['full_scale_samples']} "
                f"| {'OK' if r['checks_ok'] else 'FAIL'} |")
        lines.append("")
    path.write_text("\n".join(lines))


def main():
    freeze, freeze_changed = check_freeze()
    OUT.mkdir(exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    ffmpeg_version = run(["ffmpeg", "-hide_banner", "-version"]).decode().splitlines()[0]

    refs = {s: sf.read(str(AUDIO_IN / f"{s}.wav"), dtype="float64")[0] for s in SOURCES}
    print(f"PAM frozen at {freeze}. Running my codec: "
          f"{len(MODELS)} models x {len(SOURCES)} files x {len(RATES)} rates ...")
    with ThreadPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as pool:
        mine = list(pool.map(lambda a: run_mine(*a, len(refs[a[0]])),
                             [(s, m, k) for s in SOURCES for m in MODELS for k in RATES]))
    print("Running anchors (ffmpeg AAC, libopus) ...")
    anchors = [run_anchor(s, n, k, refs[s]) for s in SOURCES for n in ANCHORS for k in ANCHOR_RATES]

    print("Checking and measuring every output ...")
    rows = [measure(job, refs[job["source"]]) for job in mine + anchors]

    info = {"pam_freeze": freeze, "pam_changed_after_freeze": freeze_changed,
            "ffmpeg_version": ffmpeg_version}
    RUN_INFO.write_text(json.dumps(info, indent=2) + "\n")
    write_csv(rows, RESULTS / "results.csv")
    write_md(rows, RESULTS / "results.md", info)

    bad = [r for r in rows if not r["checks_ok"]]
    print(f"\n{len(rows)} outputs, {len(rows) - len(bad)} passed all checks.")
    for r in bad:
        print(f"  CHECK FAILED: {r['test_wav']} length_ok={r['length_ok']} lag={r['lag_after_align']} "
              f"gain={r['estimated_gain_db']} dB")
    for r in rows:
        if r["full_scale_samples"]:
            print(f"  note: {r['test_wav']} has {r['full_scale_samples']} sample(s) at full scale")
    worst = max(abs(r["actual_kbps"] / r["target_kbps"] - 1) for r in rows if r["kind"] == "mine")
    print(f"My codec: worst rate error {100 * worst:.3f} %")
    for r in rows:
        if r["kind"] == "anchor":
            print(f"  anchor {r['test_wav']}: delay removed {r['delay_removed']} samples, "
                  f"padded {r['padded_samples']}")

    run([sys.executable, str(ROOT / "scripts" / "plot_rate_quality.py")])
    print("Saved results/results.csv, results/results.md, figures/rate_quality_*.png")
    if VISQOL_CSV.exists():
        print("results/visqol.csv is from an older run. Run scripts/visqol_eval.m in MATLAB "
              "again, then scripts/add_visqol.py.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
