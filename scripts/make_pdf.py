"""Make the PDF report for the teacher: a cover page + report.md.

The cover page says where to find each part of the assignment (sections, figures,
tables and folders in the zip), so the reader can check the work quickly.
Then comes the full report.md with all its figures.

How it works:
  1. GitHub turns the Markdown into HTML (`gh api markdown`, the same look as on
     GitHub). report.md is already public, so nothing private is sent.
  2. The HTML gets print styles (A4, page numbers, small font for wide tables).
  3. Google Chrome (headless) prints it to PDF.

Links to local files are removed or pointed to GitHub, so the PDF has no paths
from this computer. The PDF is for the hand-in only; it is not in git.

Needs: gh (logged in) and Google Chrome.
Run:
    .venv/bin/python scripts/make_pdf.py          # -> pdf/aac-codec-report.pdf
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "report.md"
OUT_DIR = ROOT / "pdf"
OUT_PDF = OUT_DIR / "aac-codec-report.pdf"
REPO = "hhhjinglan-A/aac-codec"
REPO_URL = f"https://github.com/{REPO}"
DEMO_URL = "https://hhhjinglan-a.github.io/aac-codec/"
RELEASE_URL = f"{REPO_URL}/releases/tag/v1.0"
WIDE_TABLE_COLUMNS = 9          # tables with this many columns or more get a smaller font
CHROME_PATHS = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Chromium.app/Contents/MacOS/Chromium"]

COVER = f"""# Build an AAC-Style Codec and Improve Its Ear Model

**Project report** · Huang JingLan · November 2026

This PDF is the report. The zip file that comes with it has every other part of the
hand-in. The same work is online:

- Code and report: <{REPO_URL}>
- Live demo (listen and see the masking curves of every frame): <{DEMO_URL}>
- Audio outputs at 64, 96 and 128 kb/s: <{RELEASE_URL}>

## What I did, in short

- I wrote a complete AAC-style codec in Python: MDCT (2048 / 1024 / hop 1024), 49 bands,
  a baseline psychoacoustic model (PAM), PAM-guided bit allocation with a bit reservoir,
  a quantizer, my own `.bin` file format and a decoder that needs only that file.
- I added one improvement to the PAM (tonal and noise maskers, MPEG-1 Model 1 style),
  wrote the hypothesis down before the test, and compared the two PAMs with everything
  else the same, at exactly the same bit rates.
- **Main result: the improvement did not help.** By ViSQOL it is worse at 32–64 kb/s and
  about the same at 96–160 kb/s. It moves bits away from the bands above 5 kHz. In a blind
  ABX test and in listening at 64–128 kb/s I could not hear a difference.

## Where to find each part of the assignment

| Assignment requirement | Where it is |
|---|---|
| 48 kHz mono; MDCT with 2048-sample windows, 1024 coefficients, hop 1024; windowing and overlap-add | Section 2, Figure 1 |
| Accurate reconstruction before quantization, at the signal edges and for any input length | Section 2, Figure 2; zip: `4_code/results/reconstruction.md` (lengths 1 to 480000) |
| Band-dependent quantization guided by the PAM | Sections 2 and 3 |
| Quantization adjusted to a fixed bit budget | Section 2 (bit reservoir), Section 8, Table 7 |
| Binary file; decoding in a new session without the original audio | Section 2; test in `4_code/tests/test_codec.py` |
| Own quantization, allocation, storage and decoding (no existing encoder) | Section 2; a test checks the codec code |
| Baseline PAM (hearing threshold, masking, spreading); how the masking curve becomes band allowances | Section 3, Figure 3 |
| One justified improvement, the hypothesis, the rest of the codec unchanged | Section 4, Figure 4; `results/hypothesis.md` was committed before the test |
| Matched bit rates; measurements together with listening | Sections 6, 7 and 8; Tables 1–8 |
| Common EBU SQAM excerpts at 48 kHz mono; one excerpt held out (castanets) | Section 5 |
| **Deliverable 1** – encoded and decoded files, both PAMs, 3 excerpts, 64/96/128 kb/s, labelled | Zip: `1_audio_outputs/` (table in its `README.md`) |
| **Deliverable 2** – example global masking curves (input, baseline, improved) with labels | Figure 4; zip: `2_masking_curves/` |
| **Deliverable 3** – size, actual rate, compression ratio, listening and limitations for each condition; rate discrepancies; helped / harmed / unchanged | Table 7 (Section 7), Section 8, Section 6.2 |
| **Deliverable 4** – source code, dependencies, instructions to encode, decode and reproduce | Zip: `4_code/` (`README.md`, `requirements.txt`, `scripts/reproduce.py`) |
| Use of AI | Section 12 |
"""


# ---- Markdown -> HTML --------------------------------------------------------------

def render_markdown(text):
    """Markdown -> HTML with GitHub's renderer, the same as a README on GitHub."""
    # "markdown" mode renders like a README file: tables work, and a single new line
    # inside a paragraph is NOT a line break ("gfm" mode would break the lines).
    body = json.dumps({"text": text, "mode": "markdown", "context": REPO})
    done = subprocess.run(["gh", "api", "markdown", "--input", "-"], input=body,
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"gh api markdown failed: {done.stderr.strip()}")
    return done.stdout


def clean_links(html):
    """Remove links around images and send relative links to GitHub.

    Without this, the PDF would have links to files on this computer.
    """
    html = re.sub(r'<a [^>]*href="[^"#][^"]*"[^>]*>(<img [^>]*>)</a>', r"\1", html)

    def fix(m):
        href = m.group(1)
        if href.startswith(("http://", "https://", "#", "mailto:")):
            return m.group(0)
        return f'href="{REPO_URL}/blob/main/{href.lstrip("./")}"'
    return re.sub(r'href="([^"]*)"', fix, html)


def mark_wide_tables(html, min_cols=WIDE_TABLE_COLUMNS):
    """Give tables with many columns the class 'wide' (smaller font in print)."""
    out, pos = [], 0
    for m in re.finditer(r"<table>(.*?)</table>", html, flags=re.S):
        head = re.search(r"<tr>(.*?)</tr>", m.group(1), flags=re.S)
        cols = len(re.findall(r"<th", head.group(1))) if head else 0
        out.append(html[pos:m.start()])
        out.append(m.group(0).replace("<table>", '<table class="wide">', 1) if cols >= min_cols else m.group(0))
        pos = m.end()
    out.append(html[pos:])
    return "".join(out)


CSS = """
@page { size: A4; margin: 15mm 14mm 17mm;
        @bottom-center { content: counter(page) " / " counter(pages); font: 8.5pt sans-serif; color: #777; } }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font: 10pt/1.45 -apple-system, "Helvetica Neue", Arial, sans-serif; color: #111; margin: 0; }
h1 { font-size: 19pt; line-height: 1.2; margin: 0 0 6pt; }
h2 { font-size: 13.5pt; margin: 16pt 0 6pt; padding-bottom: 3pt; border-bottom: 1px solid #ddd; }
h3 { font-size: 11.5pt; margin: 12pt 0 4pt; }
h1, h2, h3, .markdown-heading { break-after: avoid; }
.anchor { display: none; }
p, li { orphans: 3; widows: 3; }
a { color: #1a5fb4; text-decoration: none; }
code { font: 8.8pt ui-monospace, Menlo, monospace; background: #f3f3f1; padding: 0 2px; border-radius: 3px; }
blockquote { margin: 6pt 0; padding: 4pt 10pt; border-left: 3px solid #ccc; color: #444; }
table { border-collapse: collapse; width: 100%; font-size: 8.6pt; margin: 6pt 0 10pt; }
th, td { border: 1px solid #cfcfcf; padding: 2.5pt 4pt; vertical-align: top; }
th { background: #f1f1ef; text-align: left; }
tr { break-inside: avoid; }
table.wide { font-size: 6.9pt; }
table.wide th, table.wide td { padding: 2pt 3pt; }
img { max-width: 100%; display: block; margin: 6pt auto 2pt; }
p:has(> img) { break-inside: avoid; break-after: avoid; margin-bottom: 0; }
hr { border: 0; border-top: 1px solid #ddd; margin: 12pt 0; }
.cover { break-after: page; font-size: 9.4pt; line-height: 1.38; }
.cover h1 { font-size: 17pt; }
.cover h2 { font-size: 12pt; margin: 10pt 0 4pt; }
.cover ul { margin: 4pt 0; }
.cover p { margin: 4pt 0; }
.cover table { font-size: 8.1pt; margin-top: 4pt; }
.cover th, .cover td { padding: 1.8pt 4pt; }
.cover td:first-child { width: 58%; }
.cover code { font-size: 7.4pt; }
"""


def html_page(cover_html, report_html, base_uri):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>AAC-style codec - project report</title>
<base href="{base_uri}">
<style>{CSS}</style></head>
<body>
<section class="cover">{cover_html}</section>
<section class="report">{report_html}</section>
</body></html>
"""


# ---- Checks (used by the tests) -------------------------------------------------------

def missing_references(cover, report):
    """Section / Figure / Table numbers named in the cover that the report does not have."""
    have = set()
    for kind, pat in (("Section", r"^## (\d+)\. "), ("Figure", r"^\*Figure (\d+)\."),
                      ("Table", r"^\*Table (\d+)\.")):
        have |= {(kind, int(n)) for n in re.findall(pat, report, flags=re.M)}
    wanted = set()
    for kind, nums in re.findall(r"(Section|Figure|Table)s? (\d+(?:(?:–| and |, )\d+)*)", cover):
        parts = re.split(r"–| and |, ", nums)
        if "–" in nums:
            a, b = int(parts[0]), int(parts[-1])
            wanted |= {(kind, n) for n in range(a, b + 1)}
        else:
            wanted |= {(kind, int(n)) for n in parts}
    return sorted(wanted - have)


# ---- Printing --------------------------------------------------------------------------

def find_chrome():
    for p in CHROME_PATHS:
        if Path(p).exists():
            return p
    found = shutil.which("google-chrome") or shutil.which("chromium")
    if not found:
        raise SystemExit("Google Chrome was not found.")
    return found


def print_pdf(html_path, pdf_path):
    with tempfile.TemporaryDirectory() as profile:      # own profile: does not touch your Chrome
        cmd = [find_chrome(), "--headless=new", "--disable-gpu", "--no-first-run",
               f"--user-data-dir={profile}", "--no-pdf-header-footer",
               "--virtual-time-budget=10000", f"--print-to-pdf={pdf_path}", html_path.as_uri()]
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        raise SystemExit(f"Chrome did not write the PDF: {done.stderr.strip()[-500:]}")


def main():
    report = REPORT.read_text()
    missing = missing_references(COVER, report)
    if missing:
        raise SystemExit(f"The cover names parts that the report does not have: {missing}")
    OUT_DIR.mkdir(exist_ok=True)
    cover_html = clean_links(render_markdown(COVER))
    report_html = mark_wide_tables(clean_links(render_markdown(report)))
    html_path = OUT_DIR / "report_print.html"
    html_path.write_text(html_page(cover_html, report_html, ROOT.as_uri() + "/"))
    print_pdf(html_path, OUT_PDF)
    html_path.unlink()                                  # it has a local path in <base>
    print(f"Wrote {OUT_PDF.relative_to(ROOT)} ({OUT_PDF.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
