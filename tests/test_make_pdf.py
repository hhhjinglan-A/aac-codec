"""Tests for scripts/make_pdf.py (the parts that do not need the network or Chrome)."""

import make_pdf


def test_cover_names_only_parts_that_exist():
    report = make_pdf.REPORT.read_text()
    assert make_pdf.missing_references(make_pdf.COVER, report) == []


def test_missing_references_finds_wrong_numbers():
    report = "## 1. Intro\n\n*Figure 1. A.*\n\n*Table 1. B.*\n"
    cover = "See Section 1, Figure 2, Tables 1–2 and Sections 1 and 3."
    assert make_pdf.missing_references(cover, report) == [("Figure", 2), ("Section", 3), ("Table", 2)]


def test_clean_links_removes_local_links():
    html = ('<a target="_blank" href="figures/a.png"><img src="figures/a.png" alt="x"></a> '
            '<a href="results/abx.md">abx</a> <a href="#top">top</a> <a href="https://x.org">x</a>')
    out = make_pdf.clean_links(html)
    assert '<img src="figures/a.png" alt="x">' in out and 'href="figures/a.png"' not in out
    assert f'href="{make_pdf.REPO_URL}/blob/main/results/abx.md"' in out
    assert 'href="#top"' in out and 'href="https://x.org"' in out


def test_mark_wide_tables():
    narrow = "<table><thead><tr><th>a</th><th>b</th></tr></thead></table>"
    wide = "<table><thead><tr>" + "<th>c</th>" * 10 + "</tr></thead></table>"
    out = make_pdf.mark_wide_tables(narrow + wide)
    assert out.count('<table class="wide">') == 1
    assert out.startswith("<table><thead>")
