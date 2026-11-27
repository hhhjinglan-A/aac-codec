"""Make every result of the project again, with one command.

Run:
    .venv/bin/python scripts/reproduce.py

It runs these steps in this order. Each step is a normal script, run in
its own Python process, so you can also run any step by hand.

  prepare     scripts/prepare_audio.py          audio_raw/ -> audio_in/ (48 kHz mono, 10 s)
  tests       pytest                            all tests in tests/
  mdct        scripts/report_reconstruction.py  results/reconstruction.md
  rates       scripts/run_rates.py              results/rates_harpsichord_baseline.md + figure
  masking     scripts/plot_masking.py           figures/masking_harpsichord_frame0094.png
  pams        scripts/plot_pam_compare.py       figures/pam_compare_harpsichord_frame0094.png
  pams_speech scripts/plot_pam_compare.py       figures/pam_compare_speech_frame0094.png
  run_all     scripts/run_all.py                2 PAMs x 3 files x 6 rates + AAC/Opus anchors
  visqol      MATLAB: scripts/visqol_eval.m     results/visqol.csv
  add_visqol  scripts/add_visqol.py             results tables, pam_comparison.md, plots
  report_figs scripts/plot_report_figures.py    reconstruction proof, spectrograms, system diagram
  abx         scripts/abx_summary.py            results/abx.md (from results/abx/*.json)
  abx_page    scripts/make_abx.py               abx/audio.js (audio for the ABX page)
  demo        scripts/make_demo.py              docs/data/ and docs/audio/ (demo page)
  pdf         scripts/make_pdf.py               PDF report with a cover page (needs gh and Chrome)
  submission  scripts/make_submission.py        submission/ folder
  release     scripts/make_release.py           release zip (decoded outputs at 64/96/128 kb/s)

You need:
  - the three EBU SQAM files in audio_raw/ (they are not in git),
  - ffmpeg, only for the anchors (my codec never uses it),
  - MATLAB with Audio Toolbox, only for ViSQOL. The script looks for MATLAB in
    $MATLAB, on the PATH and in /Applications. If it can not find MATLAB, it
    stops before the ViSQOL step and tells you what to do.

Options:
    --from STEP    start at this step (for example --from add_visqol)
    --skip STEP    leave out a step (can be used more than once)
"""

import argparse
import glob
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
SCRIPTS = ROOT / "scripts"
VISQOL_M = SCRIPTS / "visqol_eval.m"


def script(name, *args):
    """Command that runs one script in scripts/ with this Python."""
    return [PY, str(SCRIPTS / name), *args]


# (step name, command or None for a special step, what it makes)
STEPS = [
    ("prepare", script("prepare_audio.py"), "audio_in/"),
    ("tests", [PY, "-m", "pytest", "-q"], "all tests pass"),
    ("mdct", script("report_reconstruction.py"), "results/reconstruction.md"),
    ("rates", script("run_rates.py", "--file", "harpsichord.wav", "--rates", "64", "96", "128"),
     "results/rates_harpsichord_baseline.md"),
    ("masking", script("plot_masking.py", "--file", "harpsichord.wav", "--frame", "94"),
     "figures/masking_harpsichord_frame0094.png"),
    ("pams", script("plot_pam_compare.py", "--file", "harpsichord.wav", "--frame", "94", "--kbps", "64"),
     "figures/pam_compare_harpsichord_frame0094.png"),
    ("pams_speech", script("plot_pam_compare.py", "--file", "speech.wav", "--frame", "94", "--kbps", "64"),
     "figures/pam_compare_speech_frame0094.png"),
    ("run_all", script("run_all.py"), "out/, results/results.csv, results/results.md"),
    ("visqol", None, "results/visqol.csv"),
    ("add_visqol", script("add_visqol.py"), "ViSQOL in the tables, results/pam_comparison.md, figures"),
    ("report_figs", script("plot_report_figures.py"),
     "figures/reconstruction_proof.png, spectrogram_compare.png, system_diagram.png"),
    ("abx", None, "results/abx.md"),
    ("abx_page", script("make_abx.py"), "abx/audio.js"),
    ("demo", script("make_demo.py"), "docs/data/, docs/audio/"),
    ("pdf", script("make_pdf.py"), "pdf/aac-codec-report.pdf (needs gh and Google Chrome)"),
    ("submission", script("make_submission.py"), "submission/"),
    ("release", script("make_release.py"), "release/aac-codec-v1.0-outputs.zip"),
]
STEP_NAMES = [name for name, _, _ in STEPS]


def find_matlab():
    """Path of the matlab program, or None."""
    if os.environ.get("MATLAB"):
        return os.environ["MATLAB"]
    on_path = shutil.which("matlab")
    if on_path:
        return on_path
    found = sorted(glob.glob("/Applications/MATLAB_R*.app/bin/matlab"))
    return found[-1] if found else None


def visqol_command():
    """Command that runs scripts/visqol_eval.m in MATLAB without a window."""
    matlab = find_matlab()
    if matlab is None:
        return None
    path = str(VISQOL_M).replace("'", "''")      # quote for a MATLAB string
    return [matlab, "-batch", f"run('{path}')"]


def run_step(name, cmd):
    print(f"\n=== {name}: {' '.join(Path(c).name if i < 2 else c for i, c in enumerate(cmd))}", flush=True)
    start = time.time()
    done = subprocess.run(cmd, cwd=ROOT)
    if done.returncode != 0:
        raise SystemExit(f"Step '{name}' failed (exit code {done.returncode}). "
                         f"Fix it, then run again with --from {name}.")
    print(f"=== {name}: done in {time.time() - start:.1f} s", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Make every result of the project again.")
    parser.add_argument("--from", dest="start", choices=STEP_NAMES, default=STEP_NAMES[0],
                        help="start at this step")
    parser.add_argument("--skip", action="append", choices=STEP_NAMES, default=[],
                        help="leave out this step")
    args = parser.parse_args(argv)

    if not (ROOT / "audio_raw").is_dir() and STEP_NAMES.index(args.start) == 0:
        raise SystemExit("audio_raw/ is missing. Put the three EBU SQAM files there "
                         "(see README.md, 'Audio'), then run again.")

    total = time.time()
    for name, cmd, makes in STEPS[STEP_NAMES.index(args.start):]:
        if name in args.skip:
            print(f"\n=== {name}: skipped")
            continue
        if name == "visqol":
            cmd = visqol_command()
            if cmd is None:
                raise SystemExit(
                    "MATLAB was not found, so ViSQOL can not run.\n"
                    "Run scripts/visqol_eval.m in MATLAB (needs Audio Toolbox), then run:\n"
                    "    .venv/bin/python scripts/reproduce.py --from add_visqol\n"
                    "(or set the MATLAB environment variable to the matlab program).")
        if name == "abx":
            if not list((ROOT / "results" / "abx").glob("*.json")):
                print("\n=== abx: no result files in results/abx/, skipped")
                continue
            cmd = script("abx_summary.py")
        run_step(name, cmd)
        print(f"    made: {makes}")
    print(f"\nAll steps done in {(time.time() - total) / 60:.1f} min.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
