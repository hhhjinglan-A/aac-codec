# Hypothesis: baseline PAM vs improved PAM

Written on 2026-11-15, **before** the full comparison was run.
The commit that adds this file is the record of the time.

## What is different

Only the maskers. Everything else is the same in both models and in the codec:
FFT and dB SPL calibration, ATH, Schroeder spreading, the global sum, the SMR,
the bands, the quantizer, the bit allocation and the file format.

| | Baseline | Improved (MPEG-1 Model 1 style) |
|---|---|---|
| Which peaks are maskers | every local peak above the ATH | tonal peaks: 7 dB above the bins at distance 2..dk |
| Tonal masker offset | (none: all are noise) | -6.025 - 0.275 z dB |
| Noise maskers | each peak on its own, -2.025 - 0.175 z dB | the power left in each critical band, added into ONE masker, -2.025 - 0.175 z dB |

## Hypothesis

1. The baseline treats tonal parts of the sound as noise. A tone masks less
   than noise of the same level. So the baseline thinks a tone hides more
   noise than it really does. For tonal music like harpsichord, the baseline
   therefore gives too few bits to the bands near the tones.
2. The improved model should reduce audible noise at low bit rates
   (32 - 64 kb/s), most clearly for harpsichord.
3. It should help speech a little (voiced speech has harmonics).
4. It should have only a small effect on castanets, because castanets are
   short, noise-like hits with few steady tones.

## How we will test it

- Same files, same target rates (32, 48, 64, 96, 128, 160 kb/s), same codec;
  only `--model` changes.
- Main measure: ViSQOL (MOS), computed in MATLAB with `scripts/visqol_eval.m`.
  SNR, segmental SNR and log-spectral distance are also reported, but they
  do not measure what we hear, so they are only supporting evidence.
- Proposed reading of the results (can be changed before ViSQOL is run):
  - point 2 is supported if improved > baseline in ViSQOL at 32, 48 and 64 kb/s
    for harpsichord;
  - point 3 is supported if improved >= baseline for speech at most low rates;
  - point 4 is supported if |improved - baseline| < 0.1 MOS for castanets at every rate.

## Rules

- Tuning may use only speech and harpsichord. Castanets is the held-out test
  file. It is run only after the PAM is frozen (git tag `pam-freeze`).
- No parameter was tuned. 7 dB, the two offsets and the neighbourhood
  distances all come from MPEG-1 Model 1 (distances kept the same in Hz).

## Note written before the full run (development files only)

On speech and harpsichord the improved masking curve is lower near clear,
isolated tones, as expected. But in many bands it is higher than the baseline:
many harmonics fail the 7 dB test (for example when two notes are close), and
then their power goes into the critical-band noise masker. That masker uses
the TOTAL power of the band, which is often more than the single peaks of the
baseline. Median SMR (bands below 16 kHz): speech -9.5 dB (baseline) vs
-13.1 dB (improved); harpsichord -15.0 dB vs -15.7 dB. This may work against
point 1. We do not change the model because of this; the full results will show it.
