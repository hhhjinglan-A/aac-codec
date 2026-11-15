"""Add the ViSQOL scores (from MATLAB) to the result tables and plots.

Steps:
1. Read results/results.csv (from run_all.py) and results/visqol.csv
   (from scripts/visqol_eval.m in MATLAB).
2. Check that both files list exactly the same outputs, that every score
   is a real MOS value (1 - 5), and that visqol.csv is newer than every
   decoded WAV (so the scores are not from an older run).
3. Write a visqol_mos column into results.csv and results.md.
4. Run compare_pams.py (improved vs baseline) and plot_rate_quality.py.

Run:
    .venv/bin/python scripts/add_visqol.py
"""

import csv
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import compare_pams  # noqa: E402
import plot_rate_quality  # noqa: E402
import run_all  # noqa: E402

MOS_MIN, MOS_MAX = 1.0, 5.0


def read_visqol(path=run_all.VISQOL_CSV):
    """Return {test_wav: MOS} from visqol.csv. Empty cells and NaN become nan."""
    with open(path) as f:
        rows = list(csv.DictReader(f))
    return {r["test_wav"]: float(r["visqol_mos"]) if r["visqol_mos"] not in ("", None)
            else math.nan for r in rows}


def merge_visqol(rows, scores):
    """Put each ViSQOL score into its row (column visqol_mos).

    rows and scores must list exactly the same test_wav files, and every
    score must be a number between 1 and 5. Otherwise ValueError.
    """
    names = {r["test_wav"] for r in rows}
    missing, extra = sorted(names - set(scores)), sorted(set(scores) - names)
    if missing or extra:
        raise ValueError(f"visqol.csv does not match results.csv: missing {missing}, extra {extra}")
    bad = sorted(k for k, v in scores.items() if not MOS_MIN <= v <= MOS_MAX)   # nan fails too
    if bad:
        raise ValueError(f"not a valid MOS (1 - 5): {bad}")
    for r in rows:
        r[run_all.VISQOL_COL] = round(scores[r["test_wav"]], 4)
    return rows


def check_fresh(rows, visqol_path=run_all.VISQOL_CSV):
    """Stop if a decoded WAV is newer than visqol.csv (old scores)."""
    made = os.path.getmtime(visqol_path)
    old = [r["test_wav"] for r in rows if os.path.getmtime(ROOT / r["test_wav"]) > made]
    if old:
        raise SystemExit(f"{len(old)} WAV files are newer than results/visqol.csv "
                         f"(for example {old[0]}). Run scripts/visqol_eval.m in MATLAB again.")


def main():
    if not run_all.VISQOL_CSV.exists():
        raise SystemExit("No results/visqol.csv: run scripts/visqol_eval.m in MATLAB first.")
    rows = run_all.read_results()
    check_fresh(rows)
    merge_visqol(rows, read_visqol())
    info = run_all.load_run_info()
    run_all.write_csv(rows, run_all.RESULTS / "results.csv")
    run_all.write_md(rows, run_all.RESULTS / "results.md", info)
    print(f"Added ViSQOL to results/results.csv and results/results.md ({len(rows)} rows)")
    compare_pams.main()
    plot_rate_quality.main()


if __name__ == "__main__":
    main()
