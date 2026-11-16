# Improved PAM vs baseline PAM

Made by `scripts/compare_pams.py` from `results/results.csv` and the `.bin` files.
All numbers are **improved minus baseline**, same file, same target rate, same codec.

- ViSQOL (main measure): **better** / **worse** if the difference is at least 0.1 MOS; below 0.1 it is marked *small, may not be noticeable*.
- SNR and LSD: a difference below 0.5 dB counts as *about the same* (my own limit, only used for the SNR vs ViSQOL column).
- LSD is shown as *baseline - improved*, so a positive number means the improved PAM is better here too.
- SNR vs ViSQOL: *agree* = same answer; *differ* = one sees a clear change, the other does not; *OPPOSITE* = one says better, the other says worse.
- Bits >= 5 kHz = share of the value bits in bands that start at or above 5 kHz. Bandwidth = median top edge of the highest band that has bits (read from the allocation codes in the `.bin` files).
- PAM frozen at `3804525` (tag `pam-freeze`); the PAM was not changed after the tag.

## Rules written before ViSQOL was run (`results/hypothesis.md`)

| Point | Rule | Result | Supported? |
|---|---|---|---|
| 2 (harpsichord, low rates) | improved > baseline at 32, 48 and 64 kb/s | 32k: -0.111, 48k: -0.320, 64k: -0.143 | **no** |
| 3 (speech, a little better) | improved >= baseline at most low rates (at least 2 of 32, 48, 64 kb/s) | 32k: -0.144, 48k: -0.069, 64k: +0.015 -> 1 of 3 | **no** |
| 4 (castanets, small effect) | abs(improved - baseline) < 0.1 at every rate | 5 of 6 rates; largest abs difference 0.193 | **no** |

## speech

| Target | ViSQOL base -> impr | ViSQOL diff | ViSQOL says | SNR diff (dB) | segSNR diff (dB) | LSD drop (dB) | SNR vs ViSQOL | Bits >= 5 kHz base -> impr | Bandwidth base -> impr |
|---|---|---|---|---|---|---|---|---|---|
| 32 | 2.749 -> 2.605 | -0.144 | **worse** | +0.93 | +0.74 | -0.44 | **OPPOSITE** | 22.0 % -> 17.6 % | 7.5 -> 6.8 kHz |
| 48 | 3.488 -> 3.420 | -0.069 | small, may not be noticeable | +1.24 | +0.88 | -0.27 | **differ** | 37.9 % -> 35.5 % | 10.5 -> 10.5 kHz |
| 64 | 3.806 -> 3.821 | +0.015 | small, may not be noticeable | +1.32 | +0.69 | -0.10 | **differ** | 47.5 % -> 46.3 % | 11.2 -> 11.2 kHz |
| 96 | 4.100 -> 4.104 | +0.004 | small, may not be noticeable | +1.34 | +0.19 | +0.11 | **differ** | 55.8 % -> 55.8 % | 12.8 -> 12.8 kHz |
| 128 | 4.250 -> 4.299 | +0.049 | small, may not be noticeable | +0.97 | +0.32 | +0.31 | **differ** | 59.1 % -> 59.3 % | 14.2 -> 14.2 kHz |
| 160 | 4.349 -> 4.378 | +0.029 | small, may not be noticeable | +0.86 | -0.40 | +0.24 | **differ** | 60.8 % -> 61.1 % | 14.2 -> 15.0 kHz |

## harpsichord

| Target | ViSQOL base -> impr | ViSQOL diff | ViSQOL says | SNR diff (dB) | segSNR diff (dB) | LSD drop (dB) | SNR vs ViSQOL | Bits >= 5 kHz base -> impr | Bandwidth base -> impr |
|---|---|---|---|---|---|---|---|---|---|
| 32 | 3.303 -> 3.192 | -0.111 | **worse** | -0.13 | -2.07 | -0.25 | **differ** | 18.0 % -> 16.4 % | 6.8 -> 6.2 kHz |
| 48 | 3.958 -> 3.637 | -0.320 | **worse** | -0.03 | -2.19 | -0.77 | **differ** | 34.1 % -> 30.7 % | 11.2 -> 9.0 kHz |
| 64 | 4.209 -> 4.066 | -0.143 | **worse** | +0.43 | -1.73 | -0.58 | **differ** | 43.7 % -> 41.0 % | 12.0 -> 11.2 kHz |
| 96 | 4.349 -> 4.336 | -0.014 | small, may not be noticeable | +0.21 | -1.65 | -0.20 | agree | 54.1 % -> 53.0 % | 13.5 -> 13.5 kHz |
| 128 | 4.428 -> 4.428 | -0.000 | small, may not be noticeable | +0.07 | -0.92 | -0.03 | agree | 58.6 % -> 57.9 % | 14.2 -> 14.2 kHz |
| 160 | 4.495 -> 4.493 | -0.001 | small, may not be noticeable | +0.11 | -0.22 | +0.01 | agree | 61.0 % -> 60.4 % | 15.0 -> 15.0 kHz |

## castanets (held-out test file)

| Target | ViSQOL base -> impr | ViSQOL diff | ViSQOL says | SNR diff (dB) | segSNR diff (dB) | LSD drop (dB) | SNR vs ViSQOL | Bits >= 5 kHz base -> impr | Bandwidth base -> impr |
|---|---|---|---|---|---|---|---|---|---|
| 32 | 2.959 -> 2.902 | -0.056 | small, may not be noticeable | -0.15 | -0.03 | -0.10 | agree | 14.2 % -> 13.7 % | 8.2 -> 8.2 kHz |
| 48 | 3.604 -> 3.410 | -0.193 | **worse** | +0.36 | +0.36 | -0.76 | **differ** | 27.2 % -> 25.3 % | 9.0 -> 9.0 kHz |
| 64 | 3.911 -> 3.849 | -0.063 | small, may not be noticeable | +0.24 | +0.25 | -0.62 | agree | 40.0 % -> 38.8 % | 10.5 -> 10.5 kHz |
| 96 | 4.146 -> 4.179 | +0.033 | small, may not be noticeable | +0.21 | +0.10 | +0.05 | agree | 51.1 % -> 50.8 % | 13.5 -> 13.5 kHz |
| 128 | 4.285 -> 4.317 | +0.032 | small, may not be noticeable | +0.21 | -0.08 | +0.30 | agree | 56.0 % -> 56.1 % | 14.2 -> 14.2 kHz |
| 160 | 4.362 -> 4.379 | +0.017 | small, may not be noticeable | +0.24 | +0.03 | +0.22 | agree | 58.6 % -> 58.7 % | 15.0 -> 15.0 kHz |

## Why: where the differences come from

Same codec and same bit budget, so the PAM can only change *which bands get the bits*. A lower SMR means the PAM allows more noise in that band.

### A. Signal energy and SMR change by region (0-2 / 2-5 / 5-10 / 10-16 kHz)

Energy = share of the MDCT energy of the original. SMR change = mean SMR of the improved PAM minus the baseline PAM, over all frames with sound (dB).

| File | Energy share (%) | SMR change (dB) |
|---|---|---|
| speech | 91.3 / 0.9 / 6.7 / 1.1 | -2.78 / -3.61 / -3.79 / -1.79 |
| harpsichord | 88.8 / 5.5 / 2.4 / 2.4 | -0.66 / +1.16 / +0.38 / -0.71 |
| castanets | 71.1 / 12.7 / 11.1 / 3.8 | -3.46 / -3.29 / -3.56 / -2.47 |

### B. Where the bits went and where the error changed (low rates, 0-2 / 2-5 / 5-10 / 10-16 kHz)

- Bit share change = improved minus baseline, in percentage points of the value bits.
- LSD drop = baseline LSD - improved LSD in that region (dB); > 0 means improved is better there.
- segSNR change in the quiet half and the loud half of the segments (split at the median level of the original; the same segments for both models).

| File | Target | Bit share change (points) | LSD drop (dB) | segSNR change quiet / loud half (dB) | Energy in quiet half |
|---|---|---|---|---|---|
| speech | 32 | +2.6 / +1.8 / -3.6 / -0.8 | -0.39 / -0.01 / -0.78 / -0.70 | -0.76 / +2.23 | 4.3 % |
| speech | 48 | +1.9 / +0.5 / -1.6 / -0.7 | -0.19 / -0.29 / -0.46 / -0.40 | -1.17 / +2.92 | 4.3 % |
| speech | 64 | +1.1 / +0.1 / -1.1 / -0.1 | -0.06 / -0.21 / -0.52 / -0.02 | -1.48 / +2.86 | 4.3 % |
| harpsichord | 32 | -1.2 / +2.8 / -0.7 / -0.8 | +0.02 / +0.68 / -0.68 / -0.43 | -3.81 / -0.33 | 3.4 % |
| harpsichord | 48 | +0.1 / +3.2 / +0.2 / -3.6 | +0.40 / +1.39 / -0.22 / -2.54 | -4.38 / +0.00 | 3.4 % |
| harpsichord | 64 | +0.4 / +2.3 / +0.9 / -3.5 | +0.48 / +1.13 / +0.34 / -2.28 | -3.85 / +0.40 | 3.4 % |
| castanets | 32 | -0.5 / +1.0 / -0.3 / -0.2 | -0.29 / +0.65 / -0.10 / -0.37 | +0.04 / -0.09 | 2.6 % |
| castanets | 48 | +0.5 / +1.4 / -0.6 / -1.4 | +0.06 / +0.92 / -0.68 / -1.82 | +0.41 / +0.31 | 2.6 % |
| castanets | 64 | +0.3 / +1.0 / +0.5 / -1.7 | +0.02 / +0.58 / -0.23 / -1.83 | +0.27 / +0.23 | 2.6 % |
