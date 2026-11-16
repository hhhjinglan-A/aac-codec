# Results: baseline PAM vs improved PAM (+ anchors)

- Input: 10 s, 48 kHz, mono, 16-bit. Reference rate (no compression): 768 kb/s.
- Actual rate = encoded file size x 8 / 10 s. For my codec this includes the header, side info and padding. For the anchors it includes the container (MP4 for AAC, Ogg for Opus).
- Compression ratio = 768 / actual rate.
- **Anchors are only for comparison. They are NOT part of my codec.** Encoders: ffmpeg native AAC and libopus (ffmpeg version 9.0.2 Copyright (c) 2000-2026 the FFmpeg developers). Their encoder delay was removed with cross-correlation; the level was not changed.
- SNR / segSNR (1024-sample segments, limited to [-10, 35] dB) / LSD (log-spectral distance, 2048-point Hann, floor at the 16-bit noise level) / SNR < 16 kHz (MDCT bands below 16 kHz). Higher is better, except LSD.
- Checks = same length as the original, no delay left (cross-correlation lag 0), no gain: estimated gain <x,y>/<y,y> within +-0.5 dB (nothing is normalized). Level = RMS change in dB, for information only: it is negative at low rates because the codec sets coefficients to zero, which is not a gain. Clip = samples at 16-bit full scale in the output (clipping is reported, not hidden).
- ViSQOL = MOS from MATLAB Audio Toolbox `visqol()` in audio mode at 48 kHz (scale 1 - 5, higher is better), from `results/visqol.csv`. It tries to predict what listeners hear, so it is the main measure for the PAM comparison.
- PAM frozen at commit `3804525` (git tag `pam-freeze`) before castanets was run.

## speech

| Codec | Target | Actual (kb/s) | Bytes | Ratio | SNR (dB) | segSNR (dB) | LSD (dB) | SNR < 16 kHz (dB) | ViSQOL (MOS) | Gain (dB) | Level (dB) | Delay removed | Clip | Checks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Mine: baseline PAM | 32 | 32.00 | 40000 | 24.00 | 9.36 | 10.64 | 26.78 | 9.37 | 2.749 | -0.40 | -0.93 | 0 | 0 | OK |
| Mine: baseline PAM | 48 | 48.00 | 60000 | 16.00 | 11.49 | 12.81 | 22.41 | 11.50 | 3.488 | -0.22 | -0.54 | 0 | 0 | OK |
| Mine: baseline PAM | 64 | 64.00 | 80000 | 12.00 | 13.93 | 15.12 | 19.76 | 13.95 | 3.806 | -0.07 | -0.25 | 0 | 0 | OK |
| Mine: baseline PAM | 96 | 96.00 | 120000 | 8.00 | 20.33 | 21.28 | 16.75 | 20.42 | 4.100 | -0.03 | -0.07 | 0 | 0 | OK |
| Mine: baseline PAM | 128 | 128.00 | 160000 | 6.00 | 26.58 | 27.41 | 15.07 | 26.96 | 4.250 | +0.01 | -0.00 | 0 | 0 | OK |
| Mine: baseline PAM | 160 | 160.00 | 200000 | 4.80 | 32.14 | 31.67 | 14.05 | 33.38 | 4.349 | +0.00 | +0.00 | 0 | 0 | OK |
| Mine: improved PAM | 32 | 32.00 | 40000 | 24.00 | 10.29 | 11.38 | 27.22 | 10.30 | 2.605 | -0.19 | -0.61 | 0 | 0 | OK |
| Mine: improved PAM | 48 | 48.00 | 60000 | 16.00 | 12.73 | 13.69 | 22.68 | 12.75 | 3.420 | -0.02 | -0.26 | 0 | 0 | OK |
| Mine: improved PAM | 64 | 64.00 | 80000 | 12.00 | 15.25 | 15.81 | 19.86 | 15.28 | 3.821 | +0.01 | -0.12 | 0 | 0 | OK |
| Mine: improved PAM | 96 | 96.00 | 120000 | 8.00 | 21.67 | 21.47 | 16.64 | 21.80 | 4.104 | +0.01 | -0.01 | 0 | 0 | OK |
| Mine: improved PAM | 128 | 128.00 | 160000 | 6.00 | 27.55 | 27.73 | 14.76 | 28.03 | 4.299 | +0.01 | +0.00 | 0 | 0 | OK |
| Mine: improved PAM | 160 | 160.00 | 200000 | 4.80 | 33.00 | 31.27 | 13.81 | 34.46 | 4.378 | +0.00 | -0.00 | 0 | 0 | OK |
| Anchor: ffmpeg AAC | 64 | 64.78 | 80974 | 11.86 | 18.07 | 21.11 | 12.21 | 18.10 | 4.478 | +0.09 | +0.02 | 0 | 0 | OK |
| Anchor: ffmpeg AAC | 96 | 100.27 | 125336 | 7.66 | 24.71 | 27.80 | 8.27 | 24.77 | 4.657 | -0.03 | -0.05 | 0 | 0 | OK |
| Anchor: ffmpeg AAC | 128 | 131.63 | 164544 | 5.83 | 28.63 | 30.11 | 5.04 | 28.70 | 4.705 | -0.01 | -0.02 | 0 | 0 | OK |
| Anchor: libopus | 64 | 65.74 | 82177 | 11.68 | 19.22 | 16.81 | 8.34 | 19.29 | 4.655 | +0.05 | +0.00 | 0 | 0 | OK |
| Anchor: libopus | 96 | 100.10 | 125122 | 7.67 | 22.12 | 19.12 | 7.41 | 22.16 | 4.691 | +0.03 | -0.00 | 0 | 0 | OK |
| Anchor: libopus | 128 | 135.41 | 169259 | 5.67 | 25.95 | 20.71 | 6.83 | 25.99 | 4.696 | +0.01 | -0.00 | 0 | 0 | OK |

## harpsichord

| Codec | Target | Actual (kb/s) | Bytes | Ratio | SNR (dB) | segSNR (dB) | LSD (dB) | SNR < 16 kHz (dB) | ViSQOL (MOS) | Gain (dB) | Level (dB) | Delay removed | Clip | Checks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Mine: baseline PAM | 32 | 32.00 | 40000 | 24.00 | 10.05 | 17.11 | 21.40 | 10.45 | 3.303 | -0.40 | -0.84 | 0 | 0 | OK |
| Mine: baseline PAM | 48 | 48.00 | 60000 | 16.00 | 11.84 | 19.41 | 18.33 | 12.49 | 3.958 | -0.34 | -0.63 | 0 | 0 | OK |
| Mine: baseline PAM | 64 | 64.00 | 80000 | 12.00 | 13.32 | 21.21 | 16.15 | 14.30 | 4.209 | -0.25 | -0.46 | 0 | 0 | OK |
| Mine: baseline PAM | 96 | 96.00 | 120000 | 8.00 | 16.67 | 25.08 | 13.43 | 19.23 | 4.349 | -0.07 | -0.16 | 0 | 0 | OK |
| Mine: baseline PAM | 128 | 128.00 | 160000 | 6.00 | 19.21 | 28.53 | 12.20 | 25.65 | 4.428 | -0.01 | -0.06 | 0 | 0 | OK |
| Mine: baseline PAM | 160 | 160.00 | 200000 | 4.80 | 20.65 | 30.77 | 11.18 | 31.95 | 4.495 | -0.00 | -0.04 | 0 | 0 | OK |
| Mine: improved PAM | 32 | 32.00 | 40000 | 24.00 | 9.92 | 15.05 | 21.65 | 10.31 | 3.192 | -0.45 | -0.90 | 0 | 0 | OK |
| Mine: improved PAM | 48 | 48.00 | 60000 | 16.00 | 11.81 | 17.22 | 19.10 | 12.45 | 3.637 | -0.31 | -0.60 | 0 | 0 | OK |
| Mine: improved PAM | 64 | 64.00 | 80000 | 12.00 | 13.76 | 19.48 | 16.73 | 14.85 | 4.066 | -0.15 | -0.33 | 0 | 0 | OK |
| Mine: improved PAM | 96 | 96.00 | 120000 | 8.00 | 16.88 | 23.43 | 13.63 | 19.62 | 4.336 | -0.04 | -0.13 | 0 | 0 | OK |
| Mine: improved PAM | 128 | 128.00 | 160000 | 6.00 | 19.28 | 27.62 | 12.23 | 25.96 | 4.428 | -0.01 | -0.06 | 0 | 0 | OK |
| Mine: improved PAM | 160 | 160.00 | 200000 | 4.80 | 20.77 | 30.55 | 11.17 | 32.23 | 4.493 | -0.01 | -0.04 | 0 | 0 | OK |
| Anchor: ffmpeg AAC | 64 | 59.87 | 74834 | 12.83 | 16.85 | 24.45 | 10.79 | 18.31 | 4.577 | -0.04 | -0.13 | 0 | 0 | OK |
| Anchor: ffmpeg AAC | 96 | 88.99 | 111236 | 8.63 | 22.51 | 29.22 | 7.15 | 23.10 | 4.710 | -0.05 | -0.07 | 0 | 0 | OK |
| Anchor: ffmpeg AAC | 128 | 117.54 | 146925 | 6.53 | 25.49 | 31.96 | 5.14 | 26.08 | 4.723 | -0.04 | -0.05 | 0 | 0 | OK |
| Anchor: libopus | 64 | 68.11 | 85142 | 11.28 | 20.30 | 18.08 | 7.38 | 20.88 | 4.723 | +0.02 | -0.02 | 0 | 0 | OK |
| Anchor: libopus | 96 | 99.74 | 124677 | 7.70 | 22.95 | 19.73 | 5.97 | 23.61 | 4.727 | +0.02 | -0.01 | 0 | 0 | OK |
| Anchor: libopus | 128 | 126.94 | 158669 | 6.05 | 24.53 | 20.67 | 5.09 | 25.16 | 4.730 | +0.01 | -0.01 | 0 | 0 | OK |

## castanets (held-out test file)

| Codec | Target | Actual (kb/s) | Bytes | Ratio | SNR (dB) | segSNR (dB) | LSD (dB) | SNR < 16 kHz (dB) | ViSQOL (MOS) | Gain (dB) | Level (dB) | Delay removed | Clip | Checks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Mine: baseline PAM | 32 | 32.00 | 40000 | 24.00 | 6.31 | 8.32 | 27.65 | 6.54 | 2.959 | +0.18 | -0.97 | 0 | 0 | OK |
| Mine: baseline PAM | 48 | 48.00 | 60000 | 16.00 | 8.81 | 11.34 | 23.39 | 9.28 | 3.604 | +0.13 | -0.48 | 0 | 0 | OK |
| Mine: baseline PAM | 64 | 64.00 | 80000 | 12.00 | 10.85 | 13.47 | 18.92 | 11.68 | 3.911 | +0.14 | -0.23 | 0 | 0 | OK |
| Mine: baseline PAM | 96 | 96.00 | 120000 | 8.00 | 14.80 | 19.09 | 15.32 | 17.31 | 4.146 | +0.06 | -0.09 | 0 | 0 | OK |
| Mine: baseline PAM | 128 | 128.00 | 160000 | 6.00 | 17.53 | 24.62 | 13.67 | 24.14 | 4.285 | +0.02 | -0.06 | 0 | 1 | OK |
| Mine: baseline PAM | 160 | 160.00 | 200000 | 4.80 | 18.64 | 28.64 | 12.85 | 30.80 | 4.362 | +0.01 | -0.05 | 0 | 1 | OK |
| Mine: improved PAM | 32 | 32.00 | 40000 | 24.00 | 6.16 | 8.29 | 27.75 | 6.38 | 2.902 | +0.20 | -1.00 | 0 | 0 | OK |
| Mine: improved PAM | 48 | 48.00 | 60000 | 16.00 | 9.16 | 11.70 | 24.15 | 9.69 | 3.410 | +0.13 | -0.43 | 0 | 0 | OK |
| Mine: improved PAM | 64 | 64.00 | 80000 | 12.00 | 11.09 | 13.72 | 19.54 | 11.94 | 3.849 | +0.14 | -0.22 | 0 | 0 | OK |
| Mine: improved PAM | 96 | 96.00 | 120000 | 8.00 | 15.02 | 19.18 | 15.27 | 17.53 | 4.179 | +0.07 | -0.07 | 0 | 0 | OK |
| Mine: improved PAM | 128 | 128.00 | 160000 | 6.00 | 17.74 | 24.54 | 13.37 | 24.17 | 4.317 | +0.02 | -0.05 | 0 | 1 | OK |
| Mine: improved PAM | 160 | 160.00 | 200000 | 4.80 | 18.88 | 28.68 | 12.64 | 30.78 | 4.379 | +0.01 | -0.05 | 0 | 0 | OK |
| Anchor: ffmpeg AAC | 64 | 64.47 | 80584 | 11.91 | 10.33 | 15.84 | 10.10 | 10.93 | 4.526 | +0.23 | -0.18 | 0 | 0 | OK |
| Anchor: ffmpeg AAC | 96 | 100.43 | 125537 | 7.65 | 13.08 | 22.37 | 5.24 | 13.38 | 4.692 | +0.11 | -0.11 | 0 | 0 | OK |
| Anchor: ffmpeg AAC | 128 | 131.99 | 164991 | 5.82 | 26.70 | 27.28 | 3.07 | 26.72 | 4.714 | -0.04 | -0.05 | 0 | 0 | OK |
| Anchor: libopus | 64 | 62.86 | 78577 | 12.22 | 20.41 | 14.64 | 6.51 | 20.62 | 4.710 | +0.05 | +0.01 | 0 | 0 | OK |
| Anchor: libopus | 96 | 96.60 | 120753 | 7.95 | 25.12 | 19.01 | 5.43 | 25.78 | 4.730 | +0.02 | +0.00 | 0 | 0 | OK |
| Anchor: libopus | 128 | 130.01 | 162514 | 5.91 | 28.22 | 22.27 | 4.75 | 29.77 | 4.730 | +0.01 | +0.00 | 0 | 0 | OK |
