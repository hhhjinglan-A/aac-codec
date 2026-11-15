# harpsichord: bit rate test (baseline PAM)

Input: audio_in/harpsichord.wav, 480000 samples, 10.000 s, 48 kHz mono 16-bit.
Reference (no compression): 768 kb/s.
Actual rate = .bin file size x 8 / duration (header, side info and padding included).
SNR < 16 kHz uses only bands below 16000 Hz (MDCT domain).

| Target (kb/s) | Actual (kb/s) | Error | File size (bytes) | Compression ratio | SNR full band (dB) | SNR < 16 kHz (dB) | Length OK |
|---|---|---|---|---|---|---|---|
| 64 | 64.000 | +0.000 % | 80000 | 12.00 : 1 | 13.32 | 14.30 | yes |
| 96 | 96.000 | +0.000 % | 120000 | 8.00 : 1 | 16.67 | 19.23 | yes |
| 128 | 128.000 | +0.000 % | 160000 | 6.00 : 1 | 19.21 | 25.65 | yes |
