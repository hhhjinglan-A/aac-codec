"""Summarize the ABX listening test for the report.

Reads every results/abx/*.json file (downloaded from abx/index.html).
For each file it checks the data, counts the right answers again from the
trials (it does not trust the numbers that the page wrote), and does the
binomial test again with scipy. Writes results/abx.md.

The rule was written before the test (see NOTES.md and README):
- Each group has 10 trials. If the listener can not hear a difference,
  every answer is a guess, right with chance 0.5.
- p = the chance to get this many (or more) right by guessing
  (one-sided exact binomial test). p < 0.05 -> "heard a difference".
  With 10 trials this means 9 or 10 right.
- With a Bonferroni correction for 3 groups (0.05 / 3 = 0.017) the limit is
  still 9 of 10, so the correction does not change any result.
  (Bonferroni: divide the limit by the number of tests.)
- "No clear evidence" does not mean "no difference": 10 trials can only
  find a difference that is quite easy to hear.

Run:
    .venv/bin/python scripts/abx_summary.py
"""

import json
import sys
from pathlib import Path

from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import make_abx  # noqa: E402
import run_all  # noqa: E402

RESULT_FORMAT = "aac-codec-abx-result-v1"     # written by abx/index.html
ABX_DIR = ROOT / "results" / "abx"
OUT_MD = ROOT / "results" / "abx.md"
ALPHA = make_abx.ALPHA
NUM_TESTS = len(make_abx.GROUPS)

HEARD = "heard a difference"
NOT_HEARD = "no clear evidence of a difference"


def binom_p(k, n):
    """One-sided exact binomial test: P(K >= k) when K ~ Binomial(n, 0.5)."""
    return float(binomtest(k, n, 0.5, alternative="greater").pvalue)


def min_correct(n, alpha=ALPHA):
    """Smallest number of right answers (of n) with p < alpha."""
    return next(k for k in range(n + 1) if binom_p(k, n) < alpha)


def check_session(data):
    """Check one result file and count the right answers again.

    data: the JSON object from abx/index.html.
    Returns a list of group summaries in the order they were played:
    {id, source, target_kbps, block, a_model, b_model, n, correct, p}.
    ValueError if anything does not fit the test design.
    """
    if data.get("format") != RESULT_FORMAT:
        raise ValueError(f"not an ABX result file (format {data.get('format')!r})")
    n_per = make_abx.TRIALS_PER_GROUP
    if data["design"]["trials_per_group"] != n_per:
        raise ValueError(f"trials_per_group is {data['design']['trials_per_group']}, not {n_per}")
    want_ids = {make_abx.group_id(s, k) for s, k in make_abx.GROUPS}
    trials = data["trials"]
    if {t["group_id"] for t in trials} != want_ids:
        raise ValueError(f"groups are {sorted({t['group_id'] for t in trials})}, not {sorted(want_ids)}")

    summary = []
    for gid in dict.fromkeys(t["group_id"] for t in trials):         # play order
        ts = [t for t in trials if t["group_id"] == gid]
        if len(ts) != n_per:
            raise ValueError(f"{gid}: {len(ts)} trials, not {n_per}")
        a_model, b_model = ts[0]["a_model"], ts[0]["b_model"]
        if {a_model, b_model} != set(make_abx.MODELS):
            raise ValueError(f"{gid}: A and B are {a_model}, {b_model}")
        right = 0
        for t in ts:
            if (t["a_model"], t["b_model"]) != (a_model, b_model):
                raise ValueError(f"{gid}: A and B change inside the group")
            if t["x"] not in ("A", "B") or t["answer"] not in ("A", "B"):
                raise ValueError(f"{gid} trial {t['trial_in_group']}: bad x or answer")
            if t["x_model"] != (a_model if t["x"] == "A" else b_model):
                raise ValueError(f"{gid} trial {t['trial_in_group']}: x_model does not match x")
            ok = t["answer"] == t["x"]
            if t["correct"] != ok:
                raise ValueError(f"{gid} trial {t['trial_in_group']}: 'correct' is wrong in the file")
            right += ok
        page = next(g for g in data["groups"] if g["id"] == gid)
        if page["correct"] != right or page["n"] != n_per:
            raise ValueError(f"{gid}: the page says {page['correct']}/{page['n']}, "
                             f"the trials say {right}/{n_per}")
        source, kbps = ts[0]["source"], ts[0]["target_kbps"]
        summary.append({"id": gid, "source": source, "target_kbps": kbps, "block": ts[0]["block"],
                        "a_model": a_model, "b_model": b_model, "n": n_per, "correct": right,
                        "p": binom_p(right, n_per)})
    return summary


def changed_files(data, root=ROOT):
    """WAV files that are missing or have changed since the test (by SHA-256)."""
    changed = []
    for g in data["audio"]["groups"]:
        for f in g["files"].values():
            path = root / f["wav"]
            if not path.exists() or make_abx.sha256_of(path) != f["sha256"]:
                changed.append(f["wav"])
    return changed


def visqol_diffs(rows):
    """{(source, kb/s): ViSQOL improved - baseline} for my codec."""
    mos = {(r["source"], r["target_kbps"], r["model"]): r.get(run_all.VISQOL_COL)
           for r in rows if r["kind"] == "mine"}
    out = {}
    for source, kbps in make_abx.GROUPS:
        b, i = mos.get((source, kbps, "baseline")), mos.get((source, kbps, "improved"))
        out[(source, kbps)] = None if b is None or i is None else i - b
    return out


def verdict(p):
    return HEARD if p < ALPHA else NOT_HEARD


def md_text(s):
    """Make free text safe for one Markdown table cell (no HTML, no column break)."""
    s = " ".join(str(s).split())
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "\\|")


def write_md(sessions, vq, path=OUT_MD):
    """Write results/abx.md. sessions: list of (file name, data, summary, changed)."""
    n_per = make_abx.TRIALS_PER_GROUP
    need = min_correct(n_per)
    need_bonf = min_correct(n_per, ALPHA / NUM_TESTS)
    lines = [
        "# ABX listening test: baseline PAM vs improved PAM",
        "",
        "Made by `scripts/abx_summary.py` from `results/abx/*.json` (downloaded from",
        "`abx/index.html`). Do not edit by hand.",
        "",
        "## Rule (written before the test)",
        "",
        f"- {len(make_abx.GROUPS)} groups, {n_per} trials each. Group order random; A/B random in each",
        "  group; X random in each trial. File names are not shown.",
        "- If the listener can not hear a difference, each answer is a guess (chance 0.5).",
        f"- p = chance of this many or more right answers by guessing (one-sided exact binomial test).",
        f"  p < {ALPHA} means \"{HEARD}\": at least {need} of {n_per} right.",
        f"- Bonferroni for {NUM_TESTS} groups (p < {ALPHA / NUM_TESTS:.3f}) needs {need_bonf} of {n_per},"
        + (" the same limit." if need_bonf == need else " a higher limit."),
        "- \"No clear evidence\" is not proof of no difference. With only 10 trials,",
        "  only a difference that is quite easy to hear can pass.",
        "",
    ]

    for name, data, summary, changed in sessions:
        lines += [f"## Result: `{name}`", ""]
        info = [f"finished {data.get('finished')}"]
        if data.get("equipment"):
            info.append(f"equipment: {data['equipment']}")
        if data.get("audio_context_rate"):
            info.append(f"browser audio rate {data['audio_context_rate']} Hz")
        lines += ["- " + "; ".join(info), ""]
        if changed:
            lines += [f"**Warning:** these WAV files changed after the test: {', '.join(changed)}.", ""]
        lines += ["| Order | Source | Rate | Right | p (one-sided) | Result | ViSQOL improved - baseline |",
                  "|---|---|---|---|---|---|---|"]
        for g in summary:
            d = vq.get((g["source"], g["target_kbps"]))
            lines.append(f"| {g['block']} | {g['source']} | {g['target_kbps']} kb/s | {g['correct']} / {g['n']} "
                         f"| {g['p']:.3f} | {verdict(g['p'])} | {'' if d is None else f'{d:+.3f}'} |")
        lines.append("")

    if len(sessions) > 1:
        lines += ["## All result files together", "",
                  "| Source | Rate | Right | p (one-sided) | Result |", "|---|---|---|---|---|"]
        for source, kbps in make_abx.GROUPS:
            gid = make_abx.group_id(source, kbps)
            k = sum(g["correct"] for _, _, s, _ in sessions for g in s if g["id"] == gid)
            n = sum(g["n"] for _, _, s, _ in sessions for g in s if g["id"] == gid)
            p = binom_p(k, n)
            lines.append(f"| {source} | {kbps} kb/s | {k} / {n} | {p:.3f} | {verdict(p)} |")
        lines.append("")

    # Level of the two versions: a level difference could be a cue (the outputs are not normalized).
    data0 = sessions[0][1]
    lines += ["## Level of the two versions", "",
              "The outputs are not normalized. A level difference could help the listener.", "",
              "| Group | baseline (dBFS) | improved (dBFS) | improved - baseline |", "|---|---|---|---|"]
    for g in data0["audio"]["groups"]:
        b, i = g["files"]["baseline"]["rms_dbfs"], g["files"]["improved"]["rms_dbfs"]
        lines.append(f"| {g['id']} | {b:.2f} | {i:.2f} | {i - b:+.2f} dB |")
    lines.append("")

    lines += ["## Notes from the listener (in Chinese, as written)", ""]
    for name, data, summary, _ in sessions:
        for g in summary:
            lines += [f"### `{name}`: {g['source']} {g['target_kbps']} kb/s "
                      f"(A = {g['a_model']}, B = {g['b_model']})", "",
                      "| Trial | X was | Answer | Right | Plays A/B/X | Note |", "|---|---|---|---|---|---|"]
            for t in (t for t in data["trials"] if t["group_id"] == g["id"]):
                note = md_text(t.get("note", ""))
                lines.append(f"| {t['trial_in_group']} | {t['x']} ({t['x_model']}) | {t['answer']} "
                             f"| {'yes' if t['correct'] else 'no'} "
                             f"| {t['plays']['A']}/{t['plays']['B']}/{t['plays']['X']} | {note} |")
            lines.append("")
    path.write_text("\n".join(lines))


def main():
    files = sorted(ABX_DIR.glob("*.json"))
    if not files:
        raise SystemExit(f"No result files in {ABX_DIR.relative_to(ROOT)}/. "
                         "Do the test in abx/index.html and put the JSON file there.")
    sessions = []
    for f in files:
        data = json.loads(f.read_text())
        summary = check_session(data)
        changed = changed_files(data)
        sessions.append((f.name, data, summary, changed))
        for g in summary:
            print(f"{f.name}  {g['id']:16s} {g['correct']:2d}/{g['n']}  p = {g['p']:.3f}  {verdict(g['p'])}")
        if changed:
            print(f"  warning: changed since the test: {changed}")
    write_md(sessions, visqol_diffs(run_all.read_results()))
    print(f"Wrote {OUT_MD.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
