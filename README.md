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
| `results/` | Tables for the report |
| `figures/` | Plots for the report |

## Status

- [x] Prepare test audio
- [x] MDCT (perfect rebuild, max error about 2e-13)
- [x] Bands (AAC 48 kHz long-window table, 49 bands)
- [x] Baseline PAM
- [ ] Improved PAM
- [x] Quantizer and bit allocation (with bit reservoir)
- [x] Bitstream, encoder and decoder
- [x] Tests and first plots
- [ ] Compare the two PAMs (castanets only after the PAM is frozen)
