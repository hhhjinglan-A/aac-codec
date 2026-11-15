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

## Folders

| Folder | What is inside |
|---|---|
| `src/codec/` | The codec parts (MDCT, bands, models, quantizer, bit allocation, bitstream) |
| `encode.py`, `decode.py` | Command line tools |
| `scripts/` | Batch jobs and plots |
| `tests/` | Tests (run with `pytest`) |
| `audio_raw/` | Original audio (not in git) |
| `audio_in/` | Prepared 48 kHz mono audio (not in git) |

## Status

- [x] Prepare test audio
- [ ] MDCT
- [ ] Bands
- [ ] Baseline PAM
- [ ] Improved PAM
- [ ] Quantizer and bit allocation
- [ ] Bitstream, encoder and decoder
- [ ] Tests and plots
