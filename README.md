# AAC-style Perceptual Audio Codec in Python

This project is a small perceptual audio codec, written from scratch. It works in a
similar way to AAC. I wrote every part myself: the transform, the quantizer, the bit
allocation and the file format. It uses only numpy, scipy, soundfile and matplotlib.

A **perceptual codec** puts quantization noise where the ear can not hear it.
The part that decides this is the **psychoacoustic model (PAM)**. The project compares
two PAMs with everything else kept the same:

- **baseline**: every spectral peak is a noise-like masker;
- **improved**: tonal and noise maskers, in the style of MPEG-1 psychoacoustic Model 1.

**Main result: the improved PAM did not help.** By ViSQOL it is worse at 32–64 kb/s
(up to −0.32 MOS) and about the same at 96–160 kb/s. None of the rules in the
hypothesis (written before the test) is met. In a small blind ABX test I could not hear
a difference. The full story is in **[report.md](report.md)**.

- Report: [`report.md`](report.md)
- **Live demo: <https://hhhjinglan-a.github.io/aac-codec/>** — listen to the decoded outputs and see the
  spectrum, both masking curves and the bits of every frame (source: [`docs/index.html`](docs/index.html))
- **Audio outputs (64 / 96 / 128 kb/s, `.bin` + decoded WAV): [download the zip](https://github.com/hhhjinglan-A/aac-codec/releases/download/v1.0/aac-codec-v1.0-outputs.zip)**
  from [release v1.0](https://github.com/hhhjinglan-A/aac-codec/releases/tag/v1.0)
- Notes on every module (in Chinese): [`NOTES.md`](NOTES.md)

## How the codec works

![System diagram: encoder and decoder](figures/system_diagram.png)

<details>
<summary>The same diagram as text (mermaid)</summary>

```mermaid
flowchart LR
    subgraph ENC["Encoder (encode.py)"]
        A["WAV<br/>48 kHz mono"] --> B["Frames<br/>2048 samples, hop 1024"]
        B --> C["MDCT<br/>sine window"]
        B --> P["PAM<br/>baseline or improved"]
        P -- "SMR of 49 bands" --> D["Bit allocation<br/>greedy NMR + bit reservoir"]
        C --> D
        D --> Q["Scalefactors +<br/>uniform quantizer"]
        Q --> W["Bitstream writer"]
    end
    W --> F[(".bin file")]
    subgraph DEC["Decoder (decode.py): reads ONLY the .bin"]
        F --> R["Bitstream reader"] --> DQ["Dequantize"] --> IM["IMDCT +<br/>overlap-add"] --> O["WAV<br/>same length, no delay"]
    end
```

</details>

- **MDCT**: window 2048, 1024 coefficients per frame, hop 1024. The sine window cancels
  the time-domain aliasing in the overlap-add (TDAC). Without quantization the largest
  error is about 2 × 10⁻¹³.
- **Bands**: 49 scalefactor bands (the AAC table for 48 kHz, long windows).
- **PAM**: gives the signal-to-mask ratio (SMR) of each band. It is the only part that
  differs between the two models.
- **Quantizer**: a 6-bit scalefactor (1.5 dB steps) and 0 or 2–15 bits per coefficient in
  each band.
- **Bit allocation**: always gives the next bits to the band with the highest
  noise-to-mask ratio (NMR). Unused bits go to the next frame (bit reservoir).
- **File**: a 20-byte header, then per frame 49 × 4-bit allocation codes, the scalefactors
  and the values. The decoder needs nothing else.
- **Bit rate** = file size × 8 / duration. This includes the header, side info and padding.
  Every file hits the target exactly.

![MDCT without quantization rebuilds the signal](figures/reconstruction_proof.png)

*Without quantization the MDCT and the inverse MDCT give back the input (harpsichord):
the error stays about ten orders of magnitude below one 16-bit step, also at both edges.*

## Install

Python 3.13:

```bash
python3.13 -m venv .venv
```

```bash
.venv/bin/python -m pip install -r requirements.txt
```

```bash
.venv/bin/python -m pytest
```

For the full results you also need **ffmpeg** (only for the AAC/Opus anchors; my codec
never uses it) and **MATLAB with Audio Toolbox** (only for ViSQOL).

## Reproduce all results (one command)

Put the three audio files in `audio_raw/` (see [Audio](#audio)), then run:

```bash
.venv/bin/python scripts/reproduce.py
```

It runs every step in order, each in its own process:

| Step | Script | Makes |
|---|---|---|
| prepare | `scripts/prepare_audio.py` | `audio_in/` (48 kHz mono, 10 s) |
| tests | `pytest` | all tests pass |
| mdct | `scripts/report_reconstruction.py` | `results/reconstruction.md` |
| rates, masking, pams | `run_rates.py`, `plot_masking.py`, `plot_pam_compare.py` | single-file tables and masking figures |
| run_all | `scripts/run_all.py` | 2 PAMs × 3 files × 6 rates + anchors in `out/`, `results/results.csv` |
| visqol | MATLAB `scripts/visqol_eval.m` | `results/visqol.csv` |
| add_visqol | `scripts/add_visqol.py` | ViSQOL in the tables, `results/pam_comparison.md`, figures |
| abx | `scripts/abx_summary.py` | `results/abx.md` (from the saved listening results) |
| abx_page, demo | `make_abx.py`, `make_demo.py` | audio and data for the two web pages |
| submission | `scripts/make_submission.py` | the `submission/` folder |

The script finds MATLAB in `$MATLAB`, on the PATH or in `/Applications`. If there is no
MATLAB, it stops before the ViSQOL step and tells you what to do. After a stop you can go
on with `--from <step>`, for example `--from add_visqol`.

### Encode and decode one file

```bash
.venv/bin/python encode.py audio_in/harpsichord.wav audio_out/h64.bin --kbps 64 --model improved
```

```bash
.venv/bin/python decode.py audio_out/h64.bin audio_out/h64.wav
```

## Results

![ViSQOL, SNR and LSD: improved minus baseline](figures/pam_difference.png)

*Improved PAM minus baseline PAM. Red = improved is clearly worse (ViSQOL ≥ 0.1 MOS lower).*

| ViSQOL (MOS) | 32 kb/s | 48 kb/s | 64 kb/s | 96 kb/s | 128 kb/s | 160 kb/s |
|---|---|---|---|---|---|---|
| speech: baseline → improved | 2.75 → 2.61 | 3.49 → 3.42 | 3.81 → 3.82 | 4.10 → 4.10 | 4.25 → 4.30 | 4.35 → 4.38 |
| harpsichord: baseline → improved | 3.30 → 3.19 | 3.96 → 3.64 | 4.21 → 4.07 | 4.35 → 4.34 | 4.43 → 4.43 | 4.49 → 4.49 |
| castanets (held-out): baseline → improved | 2.96 → 2.90 | 3.60 → 3.41 | 3.91 → 3.85 | 4.15 → 4.18 | 4.29 → 4.32 | 4.36 → 4.38 |

**Why.** Both PAMs have the same bits, so a PAM can only choose *which bands* get them.
The improved PAM gives more bits near tones (2–5 kHz), as planned, but it takes them from
the bands above 5 kHz. The error in 10–16 kHz grows and the coded bandwidth shrinks
(harpsichord at 48 kb/s: 11.2 → 9.0 kHz). SNR hardly sees this, because those bands hold
only 1–4 % of the energy, but ViSQOL and the log-spectral distance do.

![Spectrograms of harpsichord at 48 kb/s](figures/spectrogram_compare.png)

*Harpsichord at 48 kb/s. The dashed box is 10–16 kHz: with the improved PAM 95.3 % of the
band-frames there get 0 bits (baseline: 90.8 %), so more of the box is empty.*

![Both PAMs on one harpsichord frame](figures/pam_compare_harpsichord_frame0094.png)

*Both masking curves and the bits per band on one harpsichord frame (t = 2.0 s).*

![Rate and quality, harpsichord](figures/rate_quality_harpsichord.png)

*Rate and quality for harpsichord, with the ffmpeg AAC and libopus anchors. Both of my PAMs
are far below the anchors (at 64 kb/s: 3.81–4.21 vs 4.48–4.72 MOS).*

**Listening test (ABX, blind, one listener, 10 trials each):** speech 32 kb/s 2/10,
castanets 48 kb/s 5/10, harpsichord 48 kb/s 7/10. The rule written before the test needs
9 of 10 (p < 0.05), so there is no clear evidence that I can hear a difference.
The test page is `abx/index.html`; the results are in `results/abx.md`.

**Informal listening (not blind, one listener, headphones):** at 64, 96 and 128 kb/s I could
not hear a difference from the original for any file, or between the two PAMs. At 32 kb/s the
coding problems are clear (speech: hiss; harpsichord: dull; castanets: dull, soft hits),
because the high bands get no bits there. Every condition, with file size, actual rate,
compression ratio and ViSQOL, is in Section 7 of `report.md`.

All tables are in `results/` (`results.md`, `pam_comparison.md`, `conclusion.md`,
`abx.md`) and all figures are in `figures/`.

## Download the audio outputs

[Release v1.0](https://github.com/hhhjinglan-A/aac-codec/releases/tag/v1.0) has one zip ([`aac-codec-v1.0-outputs.zip`](https://github.com/hhhjinglan-A/aac-codec/releases/download/v1.0/aac-codec-v1.0-outputs.zip), 13 MB) with
the `.bin` files and the decoded WAVs of my codec, for both PAMs, all three files, at 64,
96 and 128 kb/s. File names give the source, model, target rate and actual rate, for
example `speech_improved_64k_actual64.0k.wav`. A table inside lists the size, actual rate,
compression ratio and ViSQOL of each file. The zip has no original EBU audio. It is made by
`scripts/make_release.py`.

## Interactive demo

`docs/index.html` lets you pick a file and a rate, and switch between the original, the
baseline PAM, the improved PAM and the AAC anchor **while it plays** (it keeps the
position). When you drag the time line, it shows the spectrum, both masking curves and the
real bits of each band for that frame. The bits are read from the `.bin` files.

- Open it from your own copy: `docs/index.html` works straight from the disk, no server needed.
- Online: <https://hhhjinglan-a.github.io/aac-codec/> (GitHub Pages, `docs/` folder). There you
  can play the decoded outputs: baseline PAM, improved PAM and the AAC anchor. The
  **Original** button works only in a local copy, because the original recordings are not
  published (see [Audio](#audio)). Run `scripts/make_demo.py` (or `reproduce.py`) to make
  the local audio files.

## Audio

> Audio excerpts from EBU SQAM (Tech 3253), used for non-commercial research and evaluation only. If you are the rights holder and want these removed, please contact me.

The test audio comes from the **EBU SQAM** CD (Sound Quality Assessment Material,
EBU Tech 3253).

- **Published:** only the decoded outputs that the demo page plays (`docs/audio/<file>_<rate>k.js`:
  my codec with both PAMs, and the AAC anchor).
- **Not published:** the original recordings and the excerpts made from them
  (`audio_raw/`, `audio_in/`, `docs/audio/*_original.js`), and the other outputs
  (`out/`, `*.wav`, `*.bin`, `abx/audio.js`, `submission/`). They are all in `.gitignore`.

To run everything yourself, get the CD files from the EBU and put them in `audio_raw/`
with these names:

| File in `audio_raw/` | SQAM track | Original format | Role |
|---|---|---|---|
| `speech.wav` | 49, female speech (English) | 44.1 kHz, 16-bit, 2 channels, 23 s | development |
| `harpsichord.wav` | 40, harpsichord | 44.1 kHz, 16-bit, 2 channels, 53 s | development |
| `castanets.wav` | 27, castanets | 44.1 kHz, 16-bit, 2 channels, 20 s | **held-out test file** |

`scripts/prepare_audio.py` takes the first 10 seconds, mixes the two channels to mono,
changes the rate to 48 kHz (×160/147) and saves 16-bit WAV files with exactly 480000
samples in `audio_in/`.

**Held-out file.** Castanets was never used to make a PAM decision. The PAM was frozen
before castanets was run (git tag `pam-freeze` = commit `3804525`), and `run_all.py`
warns if a PAM file changes after the tag. The hypothesis was written before the
comparison: `results/hypothesis.md`.

**Commit hashes changed once.** Before this repository was made public (2026-11-16), the
author email of every commit was changed to a GitHub noreply address. A commit hash
depends on the email, so every hash changed. **Nothing else changed:** each commit has the
same files (the same tree), the same author and commit times, and the same message. In
the freeze commit, `pam_baseline.py`, `pam_improved.py` and `hypothesis.md` are
byte-identical to the old commit, and it is still earlier than every result commit.
The full list is in `NOTES.md`.

| What | Old hash | New hash | Time (unchanged) |
|---|---|---|---|
| Hypothesis written (`results/hypothesis.md`) and improved PAM | `5b7259e` | `46b2a71` | 2026-11-15 03:37 (-0500) |
| **PAM freeze** (tag `pam-freeze`) | `eb4d7c6` | `3804525` | 2026-11-15 03:38 (-0500) |
| First full run, castanets included | `b444807` | `730a33c` | 2026-11-15 03:44 (-0500) |
| ViSQOL results and hypothesis check | `4b732a8` | `8989f79` | 2026-11-15 13:21 (-0500) |
| ABX listening test result | `5f19d6b` | `cbc0315` | 2026-11-15 23:17 (-0500) |

## Rules of the comparison

- Only the PAM differs. Bands, quantizer, bit allocation, file format and MDCT are the
  same code, and both PAMs return the same type.
- Same files, same target rates. The file header has a PAM id field of the same size for
  both models, and the decoder does not need it.
- The decoder reads only the `.bin` file and runs in a new Python process.
- No existing encoder is used in the codec. ffmpeg is called only in `scripts/run_all.py`
  for the anchors; a test checks that `src/codec/`, `encode.py` and `decode.py` never call it.
- Outputs are never normalized.

## Folders

| Folder | What is inside |
|---|---|
| `src/codec/` | The codec parts (MDCT, bands, PAMs, quantizer, bit allocation, bitstream) |
| `encode.py`, `decode.py` | Command line tools |
| `scripts/` | Batch jobs, plots, `reproduce.py`, `make_demo.py`, `make_submission.py` |
| `tests/` | Tests (`pytest`) |
| `results/` | Tables for the report; `results/abx/` holds the ABX result file |
| `figures/` | Figures for the report |
| `docs/` | Interactive demo page (data and decoded audio in git; the original excerpts are not) |
| `abx/` | ABX listening test page (`audio.js` not in git) |
| `audio_raw/`, `audio_in/`, `audio_out/`, `out/` | Audio and codec outputs (not in git) |
| `submission/` | Course hand-in made by `scripts/make_submission.py` (not in git) |
| `release/` | Release zip made by `scripts/make_release.py` (not in git; on GitHub Releases) |
