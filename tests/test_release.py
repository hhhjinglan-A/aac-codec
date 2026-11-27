"""Tests for the release zip (make_release.py) and the submission zip (make_submission.py)."""

import zipfile

import make_release
import make_submission


def fake_rows():
    rows = []
    for source in ("speech", "harpsichord", "castanets"):
        for model in ("baseline", "improved"):
            for kbps in (32, 64, 96, 128, 160):
                stem = f"{source}_{model}_{kbps}k_actual{kbps}.0k"
                rows.append({"source": source, "model": model, "kind": "mine", "target_kbps": kbps,
                             "actual_kbps": float(kbps), "file_bytes": kbps * 1250,
                             "encoded_file": f"out/{stem}.bin", "test_wav": f"out/{stem}.wav",
                             "visqol_mos": 4.0})
        rows.append({"source": source, "model": "aac", "kind": "anchor", "target_kbps": 64,
                     "actual_kbps": 64.5, "file_bytes": 80600, "encoded_file": f"out/{source}_aac.m4a",
                     "test_wav": f"out/{source}_aac.wav", "visqol_mos": 4.5})
    return rows


def test_release_has_only_my_outputs_at_the_three_rates():
    rows = make_release.release_rows(fake_rows())
    assert len(rows) == 3 * 2 * 3
    assert {r["target_kbps"] for r in rows} == {64, 96, 128}
    assert all(r["kind"] == "mine" for r in rows)
    files = make_release.release_files(rows)
    assert len(files) == 36                               # a .bin and a .wav for each row
    names = [a for a, _ in files]
    assert all(a.startswith(f"{make_release.NAME}/") for a in names)
    assert not any("aac" in a.split("/")[-1] or "original" in a for a in names)


def test_release_zip(tmp_path):
    rows = make_release.release_rows(fake_rows())
    (tmp_path / "out").mkdir()
    for r in rows:
        (tmp_path / r["encoded_file"]).write_bytes(b"bin")
        (tmp_path / r["test_wav"]).write_bytes(b"wav")
    out = tmp_path / "r.zip"
    assert make_release.write_zip(rows, out=out, root=tmp_path) == 36
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        readme = z.read(f"{make_release.NAME}/README.md").decode()
    assert len(names) == 37
    assert make_release.ATTRIBUTION in readme
    assert "| speech | baseline | 64 | 64.00 | 80000 | 12.0 : 1 | 4.000 |" in readme


def test_submission_zip(tmp_path):
    folder = tmp_path / "sub"
    (folder / "a").mkdir(parents=True)
    (folder / "README.md").write_text("x")
    (folder / "a" / "b.txt").write_text("y")
    (folder / "a" / ".DS_Store").write_text("mac")            # left out
    (folder / "a" / "._b.txt").write_text("mac")              # left out
    size = make_submission.zip_folder(folder, tmp_path / "hand_in.zip")
    assert size > 0
    with zipfile.ZipFile(tmp_path / "hand_in.zip") as z:
        assert sorted(z.namelist()) == ["hand_in/README.md", "hand_in/a/b.txt"]
