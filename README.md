# AAC-style Audio Codec in Python

This project is a small audio codec. It works in a similar way to AAC.
I write every part myself: the transform, the quantizer, the bit allocation and the file format.
I only use numpy, scipy, soundfile and matplotlib.

The project also compares two psychoacoustic models (PAM).
A psychoacoustic model guesses which sounds the ear cannot hear.
The codec can then use fewer bits for those sounds.

## Main settings

- Input: 48 kHz, mono (one channel).
- Transform: MDCT with a 2048-sample sine window. Each frame gives 1024 numbers. The hop is 1024 samples.
- Reference rate: 48 kHz x 16 bit x 1 channel = 768 kb/s (no compression).
- Real bit rate = (size of the .bin file in bytes x 8) / (audio length in seconds).
  This includes the header, side info and padding.

## Setup

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Step 1: prepare the test audio

Put the three original files in `audio_raw/`:
`speech.wav`, `harpsichord.wav`, `castanets.wav`.

Then run:

```bash
.venv/bin/python scripts/prepare_audio.py
```

The script takes the first 10 seconds of each file.
It mixes the channels to mono and changes the sample rate to 48 kHz.
It saves 16-bit WAV files in `audio_in/`. Each file has exactly 480000 samples.

`castanets.wav` is the held-out test file. I do not use it when I tune the models.
I only use it at the end, for the final test.

## Encode and decode

```bash
.venv/bin/python encode.py audio_in/harpsichord.wav audio_out/h64.bin --kbps 64 --model baseline
.venv/bin/python decode.py audio_out/h64.bin audio_out/h64.wav
```

The decoder reads only the `.bin` file. It does not need the original audio,
and it does not load the psychoacoustic model or the bit allocation code.

### File format

- Header (20 bytes): `JHAC`, version, sample rate, number of samples,
  number of frames, target kb/s, PAM model id.
- Each frame: 49 x 4-bit allocation codes, a 6-bit scalefactor for each band
  that has bits, then the quantized values.
- The end of the file is padded to a whole byte.

## Reports and plots

```bash
.venv/bin/python -m pytest                                   # all tests
.venv/bin/python scripts/report_reconstruction.py            # MDCT check -> results/reconstruction.md
.venv/bin/python scripts/plot_masking.py --file harpsichord.wav --time 2.0
.venv/bin/python scripts/run_rates.py --file harpsichord.wav --rates 64 96 128
```

First results (harpsichord, baseline PAM), from `results/rates_harpsichord_baseline.md`:

| Target | Actual | File size | Ratio | SNR full band | SNR < 16 kHz |
|---|---|---|---|---|---|
| 64 kb/s | 64.000 kb/s | 80000 B | 12 : 1 | 13.32 dB | 14.30 dB |
| 96 kb/s | 96.000 kb/s | 120000 B | 8 : 1 | 16.67 dB | 19.23 dB |
| 128 kb/s | 128.000 kb/s | 160000 B | 6 : 1 | 19.21 dB | 25.65 dB |

SNR is not a measure of what we hear. A perceptual codec puts noise where
the ear cannot hear it, so the SNR can be low while the sound is good.
Bands above about 16 kHz get almost no bits, because the hearing threshold
is very high there.

## Full comparison: baseline PAM vs improved PAM

```bash
.venv/bin/python scripts/run_all.py          # about 15 s
```

This runs 2 models x 3 files x 6 rates (32, 48, 64, 96, 128, 160 kb/s),
checks every output, measures it, and writes:

- `out/` - all `.bin` and decoded `.wav` files, named
  `{source}_{model}_{target}k_actual{actual:.1f}k.bin / .wav`
- `results/results.csv` and `results/results.md` - one row per output
- `figures/rate_quality_<file>.png` - bit rate vs quality, one plot per file

Measures: SNR, segmental SNR, log-spectral distance, and SNR below 16 kHz.
Checks: same length as the original, no delay, no gain (nothing is normalized).

### Anchors (only for comparison)

The anchors are **not part of my codec**. They are made with ffmpeg
(the native AAC encoder and libopus) at 64, 96 and 128 kb/s, only to show
where my codec stands. They are decoded to 48 kHz mono WAV. Their encoder
delay is removed with cross-correlation, and their level is not changed.
Their actual rate includes the container (MP4 or Ogg). My codec never calls
ffmpeg or any other encoder; a test checks this.

### ViSQOL (MATLAB)

ViSQOL is a quality measure that tries to predict what listeners hear.
After `run_all.py`, open MATLAB (needs Audio Toolbox) and run:

```matlab
run('scripts/visqol_eval.m')
```

It writes `results/visqol.csv`. Then run:

```bash
.venv/bin/python scripts/add_visqol.py
```

This checks that the scores belong to the current outputs, adds a ViSQOL column
to `results/results.csv` and `results/results.md`, adds a ViSQOL panel to the plots,
and runs `scripts/compare_pams.py`. That script writes `results/pam_comparison.md`
(improved minus baseline, the hypothesis rules checked by code, and where the bits went)
and `figures/pam_difference.png`.

### Result

The improved PAM did **not** make the codec better. By ViSQOL it is worse at
32 - 64 kb/s (most at 48 kb/s for harpsichord: -0.32 MOS) and about the same at
96 - 160 kb/s. None of the three rules in `results/hypothesis.md` is met.
SNR does not show this: the improved PAM moves bits to the low bands, which hold
most of the energy, and takes them from the 10 - 16 kHz bands. The full story is in
`results/conclusion.md`.

### Listening test (ABX)

ViSQOL is a model, so the three clearest cases are checked by ear:
speech 32 kb/s, harpsichord 48 kb/s and castanets 48 kb/s (baseline vs improved).
In an ABX test you hear A, B and X. X is the same as A or as B, chosen at random.
You say which one. If you are right much more often than by guessing, you can hear
a difference.

```bash
.venv/bin/python scripts/make_abx.py      # writes abx/audio.js (about 8 MB, not in git)
```

Then open `abx/index.html` in a browser (no server needed). There are 10 trials
per group, and the group order, A/B and X are random. File names are not shown.
At the end the page shows the right answers and a p value for each group, and you
can download a JSON file. Put it in `results/abx/` and run:

```bash
.venv/bin/python scripts/abx_summary.py   # writes results/abx.md
```

Rule (written before the test): one-sided exact binomial test, p < 0.05, so at least
9 of 10 right in a group. (A binomial test asks: how likely is this many right
answers by pure guessing?)

Result (one listener, headphones): speech 2/10, castanets 5/10, harpsichord 7/10.
No group reached 9 of 10, so I could not hear a clear difference between the two
PAMs. Details: `results/abx.md` and `results/conclusion.md`.

### Held-out file

`castanets.wav` is the held-out test file. The PAM was frozen before it was
run (git tag `pam-freeze`). `run_all.py` will not run without this tag.
The hypothesis was written before the comparison: `results/hypothesis.md`.

## Folders

| Folder | What is inside |
|---|---|
| `src/codec/` | The codec parts (MDCT, bands, models, quantizer, bit allocation, bitstream) |
| `encode.py`, `decode.py` | Command line tools |
| `scripts/` | Batch jobs and plots |
| `tests/` | Tests (run with `pytest`) |
| `audio_raw/` | Original audio (not in git) |
| `audio_in/` | Prepared 48 kHz mono audio (not in git) |
| `audio_out/` | `.bin` files and decoded WAV files (not in git) |
| `out/` | All outputs of `run_all.py`, mine and anchors (not in git) |
| `abx/` | ABX listening test page (`audio.js` is made by `scripts/make_abx.py`, not in git) |
| `results/` | Tables for the report; `results/abx/` holds the ABX result files |
| `figures/` | Plots for the report |

## Status

- [x] Prepare test audio
- [x] MDCT (perfect rebuild, max error about 2e-13)
- [x] Bands (AAC 48 kHz long-window table, 49 bands)
- [x] Baseline PAM
- [x] Improved PAM (MPEG-1 Model 1 tonal / noise maskers)
- [x] Quantizer and bit allocation (with bit reservoir)
- [x] Bitstream, encoder and decoder
- [x] Tests and first plots
- [x] Compare the two PAMs: SNR, segmental SNR, spectral distance, anchors
- [x] ViSQOL scores and the conclusion (`results/conclusion.md`)
- [x] ABX listening test page (`abx/index.html`)
- [x] ABX test done; result in `results/abx.md` and `results/conclusion.md`
