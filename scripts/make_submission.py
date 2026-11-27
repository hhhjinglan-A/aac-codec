"""Make the submission/ folder for the course hand-in.

The folder has one part for each of the four things the assignment asks for:

  submission/
    README.md                   which folder answers which part
    1_audio_outputs/            input WAVs, my .bin files and decoded WAVs (both PAMs,
                                all rates), and the AAC / Opus anchors, with a table
    2_masking_curves/           masking curve figures (and what they show)
    3_evaluation_report/        report.md with its figures and result tables
    4_code/                     the code to make everything again (scripts/reproduce.py)

The folder is made again from scratch each time (the old one is deleted
first). It is not in git, because it has audio (EBU SQAM excerpts) and it
only copies files that are already in the project.

Run (after scripts/run_all.py and scripts/add_visqol.py):
    .venv/bin/python scripts/make_submission.py
    .venv/bin/python scripts/make_submission.py --zip ../aac_codec_submission.zip   # also zip it
"""

import argparse
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import run_all  # noqa: E402

OUT = ROOT / "submission"
AUDIO = "1_audio_outputs"
MASKING = "2_masking_curves"
REPORT = "3_evaluation_report"
CODE = "4_code"

# Figures with masking curves, and one line about each.
MASKING_FIGURES = {
    "masking_harpsichord_frame0094.png":
        "Baseline PAM on one harpsichord frame (t = 2.0 s): input spectrum, threshold in quiet "
        "(ATH) and the global masking curve, in dB SPL.",
    "pam_compare_harpsichord_frame0094.png":
        "Both PAMs on the same harpsichord frame: the two masking curves, the tonal and noise "
        "maskers of the improved PAM, and the bits per band that each PAM gets with the same budget.",
    "pam_compare_speech_frame0094.png":
        "The same comparison on one speech frame (t = 2.0 s).",
    "bits_per_band_harpsichord_baseline.png":
        "Average bits per band (over all frames with sound) for harpsichord with the baseline PAM "
        "at 64, 96 and 128 kb/s: the result of the masking curves in the bit allocation.",
}

# What goes into 4_code (paths in the project).
CODE_PATHS = ["src", "scripts", "tests", "encode.py", "decode.py", "requirements.txt",
              "pyproject.toml", ".gitignore", "README.md", "NOTES.md", "report.md",
              "results", "figures", "abx/index.html", "docs/index.html", "docs/data", "docs/.nojekyll"]
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".DS_Store")

LABEL = {"baseline": "my codec, baseline PAM", "improved": "my codec, improved PAM",
         "aac": "anchor: ffmpeg AAC", "opus": "anchor: libopus"}


def copy(src, dst):
    """Copy one file or folder (made with its parent folders)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, ignore=IGNORE)
    else:
        shutil.copy2(src, dst)


def audio_folder(rows, out, root=ROOT):
    """Copy the audio and write a table. Returns the number of files copied."""
    count = 0
    lines = ["# 1. Audio outputs", "",
             "All files are 10 s, 48 kHz, mono. `input/` has the original excerpts (the reference).",
             "`baseline/` and `improved/` have my `.bin` files and the WAV that `decode.py` made from them.",
             "`anchors/` has the ffmpeg AAC and libopus files (only for comparison; not my codec).",
             "",
             "Actual rate = file size x 8 / 10 s (header, side info and padding included; for the",
             "anchors the container is included). ViSQOL is from MATLAB (scale 1 - 5).",
             "",
             "| Source | Codec | Target (kb/s) | Actual (kb/s) | Bytes | ViSQOL | Encoded file | Decoded WAV |",
             "|---|---|---|---|---|---|---|---|"]
    for src in sorted((root / "audio_in").glob("*.wav")):
        copy(src, out / "input" / src.name)
        count += 1
    order = {m: i for i, m in enumerate(["baseline", "improved", "aac", "opus"])}
    for r in sorted(rows, key=lambda r: (run_all.SOURCES.index(r["source"]), order[r["model"]],
                                         r["target_kbps"])):
        folder = r["model"] if r["kind"] == "mine" else "anchors"
        enc, wav = root / r["encoded_file"], root / r["test_wav"]
        copy(enc, out / folder / enc.name)
        copy(wav, out / folder / wav.name)
        count += 2
        v = r.get(run_all.VISQOL_COL)
        vq = "" if v in (None, "") else f"{float(v):.3f}"
        lines.append(f"| {r['source']} | {LABEL[r['model']]} | {r['target_kbps']} | {float(r['actual_kbps']):.2f} "
                     f"| {r['file_bytes']} | {vq} | `{folder}/{enc.name}` | `{folder}/{wav.name}` |")
    (out / "README.md").write_text("\n".join(lines) + "\n")
    return count


def masking_folder(out, root=ROOT):
    lines = ["# 2. Masking curves", "",
             "Made by `scripts/plot_masking.py`, `scripts/plot_pam_compare.py` and `scripts/run_rates.py`.",
             "Frame 94 is the frame at t = 2.0 s; the same frame is used for every file.",
             "The castanets file is the held-out test file, so it is not used in these plots.",
             "The demo page (`4_code/docs/index.html`) shows the masking curves of both PAMs for",
             "every frame of all three files.", ""]
    for name, text in MASKING_FIGURES.items():
        copy(root / "figures" / name, out / name)
        lines += [f"- `{name}`: {text}"]
    (out / "README.md").write_text("\n".join(lines) + "\n")


PDF = ROOT / "pdf" / "aac-codec-report.pdf"     # made by scripts/make_pdf.py
PDF_NAME = "report.pdf"


def report_folder(out, root=ROOT, pdf=PDF):
    """Figures and full tables. The report itself is report.pdf at the top of the hand-in;
    only when there is no PDF does report.md go here instead."""
    if not pdf.exists():
        copy(root / "report.md", out / "report.md")
    copy(root / "figures", out / "figures")
    copy(root / "results", out / "results")


def code_folder(out, root=ROOT):
    for p in CODE_PATHS:
        if (root / p).exists():
            copy(root / p, out / p)


def write_index(out, num_audio, has_pdf=False):
    start = (f"**Start with `{PDF_NAME}`** (here, at the top): the full report. Its first page shows\n"
             "where each part of the assignment is. The folders below have everything else.\n\n") if has_pdf else ""
    text = f"""# Submission: AAC-style perceptual audio codec

{start}| Part of the assignment | Folder | What is inside |
|---|---|---|
| 1. Audio outputs | `{AUDIO}/` | {num_audio} files: input excerpts, `.bin` + decoded WAV for both PAMs at 32 - 160 kb/s, AAC/Opus anchors. Table in `{AUDIO}/README.md`. |
| 2. Masking curves | `{MASKING}/` | Masking curve figures for the baseline and improved PAM. |
| 3. Evaluation report | `{PDF_NAME}` and `{REPORT}/` | `{PDF_NAME}` is the report. `{REPORT}/` has `figures/` (all figures in full size) and `results/` (the full result tables). |
| 4. Reproducible code | `{CODE}/` | The codec, tests and scripts. `README.md` explains setup; `scripts/reproduce.py` makes every result again. |

Made by `scripts/make_submission.py`. The audio comes from the EBU SQAM test recordings
and is only for this hand-in; it is not published.
"""
    (out / "README.md").write_text(text)


def zip_folder(folder, zip_path, top=None):
    """Zip every file in `folder` under one top folder (default: the zip's name).

    macOS extras (.DS_Store, ._* files) are left out. Returns the zip size in bytes.
    """
    zip_path = Path(zip_path)
    top = top or zip_path.stem
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file() and f.name != ".DS_Store" and not f.name.startswith("._"):
                z.write(f, f"{top}/{f.relative_to(folder).as_posix()}")
    return zip_path.stat().st_size


def main(argv=None):
    parser = argparse.ArgumentParser(description="Make the submission/ folder.")
    parser.add_argument("--zip", help="also write the folder as this .zip file")
    args = parser.parse_args(argv)
    if not (ROOT / "report.md").exists():
        raise SystemExit("report.md is missing.")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    rows = run_all.read_results()
    num_audio = audio_folder(rows, OUT / AUDIO)
    masking_folder(OUT / MASKING)
    report_folder(OUT / REPORT)
    code_folder(OUT / CODE)
    has_pdf = PDF.exists()
    if has_pdf:
        copy(PDF, OUT / PDF_NAME)            # one copy only, at the top, so it is seen first
    else:
        print("note: pdf/aac-codec-report.pdf is missing; run scripts/make_pdf.py to add the PDF")
    write_index(OUT, num_audio, has_pdf)
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    print(f"Wrote {OUT.relative_to(ROOT)}/ ({size:.0f} MB, {num_audio} audio files)")
    if args.zip:
        zsize = zip_folder(OUT, args.zip)
        print(f"Wrote {args.zip} ({zsize / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
