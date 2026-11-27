"""Make the audio zip for the GitHub release (decoded outputs only).

For each file (speech, harpsichord, castanets), each PAM (baseline, improved) and
each rate the assignment asks for (64, 96, 128 kb/s), the zip has:
  - the .bin file that my encoder wrote (header, side info and padding included),
  - the WAV that decode.py made from that .bin file.
It also has README.md with a table (source, model, target, actual rate, bytes,
compression ratio, ViSQOL) and the audio attribution.

It has NO original EBU audio (not audio_raw/, not audio_in/) and no anchors.

Run (after scripts/run_all.py and scripts/add_visqol.py):
    .venv/bin/python scripts/make_release.py      # -> release/aac-codec-v1.0-outputs.zip
"""

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import run_all  # noqa: E402
from codec.constants import REFERENCE_KBPS  # noqa: E402

VERSION = "v1.0"
RATES = [64, 96, 128]                      # the rates the assignment asks for
NAME = f"aac-codec-{VERSION}-outputs"
OUT = ROOT / "release" / f"{NAME}.zip"
ZIP_TIME = (2026, 11, 15, 0, 0, 0)         # fixed time in the zip, so the same files give the same zip

ATTRIBUTION = ("Audio excerpts from EBU SQAM (Tech 3253), used for non-commercial research and "
               "evaluation only. If you are the rights holder and want these removed, please contact me.")


def release_rows(rows, rates=RATES):
    """Rows of my codec (both PAMs) at the release rates, in a fixed order."""
    order = {s: i for i, s in enumerate(run_all.SOURCES)}
    mine = [r for r in rows if r["kind"] == "mine" and r["target_kbps"] in rates]
    return sorted(mine, key=lambda r: (order[r["source"]], run_all.MODELS.index(r["model"]), r["target_kbps"]))


def release_files(rows):
    """[(name in the zip, path in the project)] for the .bin and the decoded WAV of each row."""
    files = []
    for r in rows:
        for key in ("encoded_file", "test_wav"):
            path = Path(r[key])
            files.append((f"{NAME}/{r['model']}/{path.name}", path))
    return files


def readme_text(rows):
    """README.md for the zip: what is inside, the table and the attribution."""
    lines = [f"# AAC-style codec {VERSION}: decoded outputs at {', '.join(map(str, RATES))} kb/s", "",
             f"> {ATTRIBUTION}", "",
             "Only decoded outputs of my codec are here. The original EBU recordings are not.", "",
             "- `baseline/` and `improved/`: for each file, the `.bin` file (what the encoder wrote)",
             "  and the WAV that `decode.py` made from it. 48 kHz, mono, 16-bit, 10 s, same length",
             "  and level as the input, no delay.",
             "- File names: `{source}_{model}_{target}k_actual{actual}k`.",
             "- Actual rate = .bin size x 8 / 10 s (header, side info and padding included).",
             f"  Compression ratio = {REFERENCE_KBPS:.0f} kb/s / actual rate. ViSQOL: MATLAB, scale 1 - 5.",
             "- Code, report and demo: https://github.com/hhhjinglan-A/aac-codec", "",
             "| Source | PAM | Target (kb/s) | Actual (kb/s) | Bytes | Ratio | ViSQOL | Files |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        v = r.get(run_all.VISQOL_COL)
        vq = "" if v in (None, "") else f"{float(v):.3f}"
        stem = Path(r["encoded_file"]).stem
        lines.append(f"| {r['source']} | {r['model']} | {r['target_kbps']} | {float(r['actual_kbps']):.2f} "
                     f"| {r['file_bytes']} | {REFERENCE_KBPS / float(r['actual_kbps']):.1f} : 1 | {vq} "
                     f"| `{r['model']}/{stem}.bin`, `.wav` |")
    return "\n".join(lines) + "\n"


def write_zip(rows, out=OUT, root=ROOT):
    """Write the zip. Returns the number of audio and .bin files in it."""
    out.parent.mkdir(parents=True, exist_ok=True)
    files = release_files(rows)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        info = zipfile.ZipInfo(f"{NAME}/README.md", date_time=ZIP_TIME)
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, readme_text(rows))
        for arcname, path in files:
            info = zipfile.ZipInfo(arcname, date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, (root / path).read_bytes())
    return len(files)


def main():
    rows = release_rows(run_all.read_results())
    n = write_zip(rows)
    print(f"Wrote {OUT.relative_to(ROOT)}: {n} files, {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
