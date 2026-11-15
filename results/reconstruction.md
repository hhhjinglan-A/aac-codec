# MDCT reconstruction test (no quantization)

MDCT: window 2048, hop 1024, sine window, TDAC overlap-add.
Error = input - output. SNR = 10 log10(sum x^2 / sum error^2).

| Group | Signal | Length OK | Max error | RMS error | SNR (dB) |
|---|---|---|---|---|---|
| random | uniform noise, L=1 | yes | 3.47e-18 | 3.47e-18 | 316.7 |
| random | uniform noise, L=2 | yes | 2.78e-16 | 2.29e-16 | 305.7 |
| random | uniform noise, L=100 | yes | 5.10e-14 | 1.79e-14 | 269.6 |
| random | uniform noise, L=1023 | yes | 8.44e-14 | 2.70e-14 | 266.6 |
| random | uniform noise, L=1024 | yes | 8.87e-14 | 2.56e-14 | 266.7 |
| random | uniform noise, L=1025 | yes | 9.94e-14 | 2.76e-14 | 266.6 |
| random | uniform noise, L=2048 | yes | 1.18e-13 | 3.45e-14 | 264.3 |
| random | uniform noise, L=12345 | yes | 1.49e-13 | 3.87e-14 | 263.4 |
| random | uniform noise, L=480000 | yes | 1.83e-13 | 3.96e-14 | 263.3 |
| impulse | impulse at start (n=0), L=1024 | yes | 1.93e-14 | 1.55e-15 | 266.1 |
| impulse | impulse at middle (n=512), L=1024 | yes | 1.48e-14 | 1.44e-15 | 266.7 |
| impulse | impulse at end (n=1023), L=1024 | yes | 1.81e-14 | 1.52e-15 | 266.2 |
| impulse | impulse at start (n=0), L=12345 | yes | 1.93e-14 | 4.46e-16 | 266.1 |
| impulse | impulse at middle (n=6172), L=12345 | yes | 1.91e-14 | 6.33e-16 | 263.1 |
| impulse | impulse at end (n=12344), L=12345 | yes | 1.95e-14 | 5.32e-16 | 264.6 |
| audio | speech.wav, L=480000 | yes | 2.40e-14 | 1.02e-15 | 277.7 |
| audio | harpsichord.wav, L=480000 | yes | 6.34e-15 | 3.56e-16 | 276.5 |
| audio | castanets.wav, L=480000 | yes | 1.91e-14 | 6.68e-16 | 271.8 |

Worst max error: 1.83e-13 (limit 1e-10). Result: PASS.
