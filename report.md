# An AAC-style perceptual audio codec in Python: does a tonal/noise masker model help?

Huang JingLan · Course project, November 2026

**Abstract.** I built a perceptual audio codec from scratch in Python. It works like
AAC: an MDCT, 49 scalefactor bands, a uniform quantizer, a greedy bit allocation and my
own file format. A psychoacoustic model (PAM) tells the codec how much noise each band
can hide. I compared a baseline PAM, which treats every spectral peak as noise, with an
improved PAM in the style of MPEG-1 Model 1, which separates tones from noise. I wrote
the hypothesis before the test: the improved PAM should help at low bit rates, most of
all for harpsichord. **The result is the opposite.** By ViSQOL the improved PAM is worse
at 32–64 kb/s (up to −0.32 MOS for harpsichord at 48 kb/s) and about the same at
96–160 kb/s. None of the three rules in the hypothesis is met. The reason is in the bit
allocation: the improved PAM moves bits from the bands above 5 kHz (for the music mostly
10–16 kHz) to lower bands, so the high bands get more error and the coded bandwidth gets
smaller. SNR does not see this, but ViSQOL and the log-spectral
distance do. In a blind ABX test (one listener, 10 trials per case) I could not hear a
difference in any of the three cases, and in informal listening at 64–128 kb/s neither
model sounded different from the original.

---

## 1. Introduction

A perceptual codec does not try to keep the waveform exact. It tries to keep the
*sound* the same for a human listener. A loud sound hides (masks) quieter sounds at
nearby frequencies. So the codec can add quantization noise where the ear will not hear
it, and save bits. The part that decides "how much noise can hide here" is the
**psychoacoustic model (PAM)**.

This project has two goals:

1. Build a working AAC-style codec with only numpy, scipy, soundfile and matplotlib.
   No existing encoder is used. The decoder reads only the `.bin` file.
2. Compare two PAMs in a fair way. Everything except the PAM is the same: the bands,
   the quantizer, the bit allocation, the file format and the bit rate.

The question is: *does a PAM that separates tonal maskers from noise maskers give better
sound than a PAM that treats every masker as noise?* The answer in this project is
**no**. This report explains how I tested it and why the improved model failed.

## 2. Codec design

![System diagram](figures/system_diagram.png)

*Figure 1. The codec. Only the PAM is different between the two models. The decoder reads
only the `.bin` file and does not import the PAM or the bit allocation.*

| Part | Design |
|---|---|
| Input | 48 kHz, mono, 16-bit. No compression = 48000 × 16 = 768 kb/s. |
| Transform | MDCT, window length 2048, 1024 coefficients per frame, hop 1024 (50 % overlap). Sine window `w[n] = sin(π(n + 0.5)/2048)`. It meets the Princen–Bradley condition, so the time-domain aliasing cancels (TDAC) in the overlap-add. Long windows only. |
| Framing | 1024 zeros before the signal, and zeros after it, so every sample is in two frames. The decoder cuts the output to the original length, so there is no delay. Without quantization the largest error is 1.8 × 10⁻¹³ (`results/reconstruction.md`). |
| Bands | 49 scalefactor bands from the AAC table for 48 kHz long windows: 4 bins wide at low frequency, up to 96 bins at the top. |
| Scalefactor | One per band: the band peak rounded **up** on a 1.5 dB grid, sent as a 6-bit index. |
| Quantizer | Midtread uniform quantizer (0 is an output level). b ∈ {0, 2, 3, …, 15} bits per coefficient; step = 2·sf / (2ᵇ − 1). b = 0 sets the band to zero. |
| Bit allocation | Greedy: give the next bit step to the band with the highest noise-to-mask ratio (NMR), until the frame budget is used. A **bit reservoir** carries unused bits to the next frame. |
| File format | Header 20 bytes (magic, version, sample rate, number of samples, number of frames, target rate, PAM id). Each frame: 49 × 4-bit allocation codes, a 6-bit scalefactor for each band with bits, then the values with a fixed number of bits. Zero padding to a whole byte at the end. No entropy coding. |

**Bit rate.** The real bit rate is `file size in bytes × 8 / duration`, read with
`os.path.getsize()`. It includes the header, the side information (allocation codes and
scalefactors) and the padding. The bit budget is shared over the frames with sound, so
every file is exactly the target size (Section 8).

**Perfect reconstruction.** Without quantization, MDCT → IMDCT with overlap-add gives back
the input up to floating-point rounding (Figure 2). On a harpsichord cut whose both ends are
inside the sound, the largest error is 7.0 × 10⁻¹⁵, about ten orders of magnitude below
one 16-bit step (3.1 × 10⁻⁵). The edges are rebuilt as well as the middle, so the padding
and the TDAC overlap-add are correct.

![MDCT reconstruction without quantization](figures/reconstruction_proof.png)

*Figure 2. MDCT without quantization on harpsichord (1.0–8.5 s). Top: original and rebuilt
waveform (10 ms). Middle: largest error in each 1024-sample block (log scale) and one 16-bit
step. Bottom: the first and the last 2048 samples, where the frames include the padding zeros.*

## 3. Baseline PAM

The PAM looks at the **same** 2048-sample frame as the MDCT. It works in six steps
(`src/codec/pam_baseline.py`):

1. **Spectrum.** Hann window + 2048-point FFT. The level is set so that a full-scale sine
   is 96 dB SPL (SPL = sound pressure level). Bins 0–1023 are kept, so the PAM has the
   same bins as the MDCT.
2. **Threshold in quiet (ATH).** The Terhardt formula. Below 20 Hz the 20 Hz value is used.
3. **Maskers.** Every local peak of the spectrum that is above the ATH.
4. **Spreading.** Each masker spreads its masking over nearby frequencies with the
   Schroeder spreading function on the Bark scale. (Bark is a frequency scale that follows
   the ear's critical bands.) The baseline treats every masker as **noise-like**, with
   the MPEG-1 Model 1 noise offset −2.025 − 0.175·z dB (z in Bark).
5. **Global masking curve.** The ATH and all masker curves are added **as power**:
   T(k) = ATH(k) + Σₘ Tₘ(k).
6. **From the curve to a band allowance.** This is the only output that the encoder uses.

**How the global masking curve becomes the allowed noise of a band.** For band *b* with
bins *k* = lo … hi−1 and width W_b:

- signal power: S_b = Σₖ P(k) (sum of the spectrum power in the band);
- allowed noise power: **N_b = minₖ T(k) × W_b**. The quantization noise is spread over
  the whole band, so the band must stay below the *lowest* point of the curve in the band.
  This is a safe (conservative) choice;
- signal-to-mask ratio: **SMR_b = 10·log₁₀(S_b / N_b)** dB.

Only the SMR (a ratio) goes to the encoder. In the encoder, the allowed noise in the
MDCT domain is E_b / SMR_b, where E_b is the MDCT energy of the band. Because SMR is a
ratio, the different scaling of the FFT and the MDCT cancels out. With b bits the
predicted noise is step²/12 × W_b (never more than E_b), and NMR_b = noise / allowed.
NMR below 0 dB means "masked". The greedy loop always serves the band with the highest
NMR. When all bands are below 0 dB and bits are left, it keeps lowering the NMR.

![Baseline PAM on one harpsichord frame](figures/masking_harpsichord_frame0094.png)

*Figure 3. Baseline PAM on harpsichord, frame 94 (t = 2.0 s): input spectrum, ATH and
global masking curve.*

## 4. Improvement and hypothesis

**The improved PAM** (`src/codec/pam_improved.py`) changes **only step 3–4 (the maskers)**.
Everything else calls the baseline functions, and both models return the same
`PamResult` type.

| | Baseline | Improved (MPEG-1 Model 1 style) |
|---|---|---|
| Tonal maskers | none (all peaks are noise) | a peak that is ≥ 7 dB above the bins at distance 2…dk (dk = 4, 6, 12, 24 bins, the Model 1 distances in Hz). Level = power of bins k−1, k, k+1. Offset −6.025 − 0.275·z dB |
| Noise maskers | each peak on its own, offset −2.025 − 0.175·z dB | remove the tonal peaks and their neighbours; add up the power left in each critical band (1 Bark) into **one** masker at the geometric-mean bin; same noise offset |
| ATH check | maskers below the ATH are removed | the same |

No parameter was tuned: 7 dB, both offsets and the distances come from Model 1.

**The idea.** A tone masks less than noise of the same level. The baseline treats tones
as noise, so it puts the masking curve too high near tones and gives those bands too few
bits.

**Hypothesis** (`results/hypothesis.md`, written and committed before the full test):

1. The baseline gives too few bits to bands near tones in tonal music.
2. The improved PAM should reduce audible noise at 32–64 kb/s, most clearly for
   harpsichord. *Rule: improved > baseline in ViSQOL at 32, 48 and 64 kb/s for harpsichord.*
3. It should help speech a little. *Rule: improved ≥ baseline at most low rates (2 of 3).*
4. It should have only a small effect on castanets. *Rule: |difference| < 0.1 MOS at every rate.*

A note written before the full run already showed a risk: on the development files many
harmonics fail the 7 dB test (for example when two notes are close). Their power then goes
into the critical-band noise masker, which uses the **total** power of the band. This is
often more than the single peaks of the baseline, so the improved curve can be *higher*.
I did not change the model because of this note.

![Both PAMs on one harpsichord frame](figures/pam_compare_harpsichord_frame0094.png)

*Figure 4. Both PAMs on the same harpsichord frame (same bit budget, 64 kb/s). Near the
clear tones around 250 Hz the improved curve is lower, as planned. In this frame it is
mostly higher above about 4 kHz, and the improved PAM codes 29 bands instead of 31 (bottom).*

## 5. Experiments

**Audio.** Three 10-second excerpts from the EBU SQAM test recordings, made 48 kHz mono
16-bit by `scripts/prepare_audio.py` (exactly 480000 samples each):

| File | Role |
|---|---|
| speech (female, English) | development: may be used to look at the PAM |
| harpsichord | development: may be used to look at the PAM |
| castanets | **held-out** final test file: never used for any PAM decision |

The PAM was **frozen** before castanets was run: git tag `pam-freeze` = commit `3804525`
(it was `eb4d7c6` before the commit email was changed for publishing; the content and
the time are the same, see the table in `README.md`).
The PAM files have not changed since then.

**Runs.** 2 PAMs × 3 files × 6 target rates (32, 48, 64, 96, 128, 160 kb/s) = 36 encodes
(`scripts/run_all.py`). Each encode and decode runs in its own process. Every output is
checked: same length as the input, no delay (cross-correlation lag 0) and no gain change
(nothing is normalized).

**Anchors** (only for comparison, **not** part of my codec): ffmpeg's native AAC encoder
and libopus at 64, 96 and 128 kb/s. Their encoder delay is removed by cross-correlation,
and their level is not changed.

**Measures.**

- **ViSQOL** (main measure): MATLAB Audio Toolbox `visqol()`, audio mode, 48 kHz, MOS
  scale 1–5. It is a model that tries to predict what listeners hear. A difference below
  0.1 MOS is marked *small, may not be noticeable*.
- SNR, segmental SNR (1024-sample segments), log-spectral distance (LSD) and SNR below
  16 kHz. These do not measure what we hear, so they are only supporting evidence.
- A blind **ABX listening test** for the three largest ViSQOL drops (Section 6.5).

**Reproduction.** `.venv/bin/python scripts/reproduce.py` makes every table and figure
in this report again (it calls MATLAB for ViSQOL).

## 6. Results

### 6.1 Rate and quality

*Table 1. ViSQOL (MOS) of my codec. Δ = improved − baseline. **Bold**: |Δ| ≥ 0.1.*

| Rate (kb/s) | speech base | speech impr | Δ | harpsichord base | harpsichord impr | Δ | castanets base | castanets impr | Δ |
|---|---|---|---|---|---|---|---|---|---|
| 32 | 2.749 | 2.605 | **−0.144** | 3.303 | 3.192 | **−0.111** | 2.959 | 2.902 | −0.056 |
| 48 | 3.488 | 3.420 | −0.069 | 3.958 | 3.637 | **−0.320** | 3.604 | 3.410 | **−0.193** |
| 64 | 3.806 | 3.821 | +0.015 | 4.209 | 4.066 | **−0.143** | 3.911 | 3.849 | −0.063 |
| 96 | 4.100 | 4.104 | +0.004 | 4.349 | 4.336 | −0.014 | 4.146 | 4.179 | +0.033 |
| 128 | 4.250 | 4.299 | +0.049 | 4.428 | 4.428 | −0.000 | 4.285 | 4.317 | +0.032 |
| 160 | 4.349 | 4.378 | +0.029 | 4.495 | 4.493 | −0.001 | 4.362 | 4.379 | +0.017 |

*Table 2. ViSQOL of the anchors (actual rate in brackets, kb/s).*

| Target | speech AAC | speech Opus | harpsichord AAC | harpsichord Opus | castanets AAC | castanets Opus |
|---|---|---|---|---|---|---|
| 64 | 4.478 (64.8) | 4.655 (65.7) | 4.577 (59.9) | 4.723 (68.1) | 4.526 (64.5) | 4.710 (62.9) |
| 96 | 4.657 (100.3) | 4.691 (100.1) | 4.710 (89.0) | 4.727 (99.7) | 4.692 (100.4) | 4.730 (96.6) |
| 128 | 4.705 (131.6) | 4.696 (135.4) | 4.723 (117.5) | 4.730 (126.9) | 4.714 (132.0) | 4.730 (130.0) |

![Rate and quality, harpsichord](figures/rate_quality_harpsichord.png)

*Figure 5. Rate and quality for harpsichord (all measures). The same plots for speech and
castanets are `figures/rate_quality_speech.png` and `figures/rate_quality_castanets.png`.*

Both PAMs are far below the anchors. At 64 kb/s my codec gets 3.81–4.21 and the
anchors get 4.48–4.72. This gap is much larger than the gap between my two PAMs.

### 6.2 The hypothesis is not supported

*Table 3. The rules written before the test (checked by code in `scripts/compare_pams.py`).*

| Point | Rule | Result | Supported? |
|---|---|---|---|
| 2: harpsichord, low rates | improved > baseline at 32, 48, 64 kb/s | −0.111, −0.320, −0.143 | **No — the opposite: worse at all three** |
| 3: speech, a little better | improved ≥ baseline at ≥ 2 of 32, 48, 64 kb/s | −0.144, −0.069, +0.015 → 1 of 3 | **No** |
| 4: castanets, small effect | \|Δ\| < 0.1 at every rate | 5 of 6 rates; 48 kb/s is −0.193 | **No** (close) |

This is the main finding of the project: **the improved PAM did not make the codec
better.** By ViSQOL it is worse at low rates, most of all for harpsichord — the file where
I expected the largest gain. At 96 kb/s and above, the two models are about the same.

### 6.3 Why: where the bits went

The codec and the bit budget are the same for both models. So the PAM can only change
**which bands get the bits**. `scripts/compare_pams.py` reads the allocation codes from
the `.bin` files and measures the error in four frequency regions.

*Table 4. Improved minus baseline at low rates, regions 0–2 / 2–5 / 5–10 / 10–16 kHz.
Bit share = change of the share of value bits, in percentage points. LSD drop > 0 means the
improved PAM has less error there. Bandwidth = median top edge of the highest coded band.*

| File | Rate | Bit share change (points) | LSD drop (dB) | Bandwidth base → impr |
|---|---|---|---|---|
| speech | 32 | +2.6 / +1.8 / −3.6 / −0.8 | −0.39 / −0.01 / −0.78 / −0.70 | 7.5 → 6.8 kHz |
| harpsichord | 32 | −1.2 / +2.8 / −0.7 / −0.8 | +0.02 / +0.68 / −0.68 / −0.43 | 6.8 → 6.2 kHz |
| harpsichord | 48 | +0.1 / +3.2 / +0.2 / **−3.6** | +0.40 / +1.39 / −0.22 / **−2.54** | **11.2 → 9.0 kHz** |
| harpsichord | 64 | +0.4 / +2.3 / +0.9 / **−3.5** | +0.48 / +1.13 / +0.34 / **−2.28** | 12.0 → 11.2 kHz |
| castanets | 48 | +0.5 / +1.4 / −0.6 / −1.4 | +0.06 / +0.92 / −0.68 / −1.82 | 9.0 → 9.0 kHz |
| castanets | 64 | +0.3 / +1.0 / +0.5 / −1.7 | +0.02 / +0.58 / −0.23 / −1.83 | 10.5 → 10.5 kHz |

![Improved minus baseline](figures/pam_difference.png)

*Figure 6. Improved minus baseline for ViSQOL, SNR and LSD at every rate. Red = improved is
clearly worse, blue = clearly better, gray = small difference.*

What the numbers show:

1. **The bits move down.** The improved PAM gives more bits to 0–2 kHz (speech) or
   2–5 kHz (harpsichord, castanets). It takes them from above 5 kHz: from 5–10 kHz for
   speech, and mostly from 10–16 kHz for harpsichord and castanets at 48–64 kb/s
   (harpsichord at 48 kb/s: −3.6 points).
2. **Point 1 of the hypothesis is partly true.** For harpsichord the improved PAM gives
   a higher SMR in 2–5 kHz (+1.2 dB on average), and the error there gets smaller
   (LSD 0.7–1.4 dB better). So it does give more bits near the tones.
3. **But the high bands pay for it.** The error in 10–16 kHz gets much larger (LSD worse
   by 1.8–2.5 dB for harpsichord and castanets at 48–64 kb/s), and the coded bandwidth
   gets smaller (harpsichord at 48 kb/s: 11.2 → 9.0 kHz). My codec has no noise filling,
   so a band with 0 bits is a hole in the spectrum. Figure 7 shows these holes: at 48 kb/s,
   90.8 % of the harpsichord band-frames in 10–16 kHz get 0 bits with the baseline PAM, and
   95.3 % with the improved PAM.
4. **A likely cause: the noise masker.** Above 10 kHz the critical bands are wide. When
   harmonics fail the 7 dB tonal test, their power is added into one noise masker with
   the **total** power of the band — the risk in the note I wrote before the test. For
   harpsichord this fits the SMR: on average it is 1.2 dB higher in 2–5 kHz and 0.7 dB
   lower in 10–16 kHz (lower SMR = more allowed noise = fewer bits), so the allocation
   moves bits from the top to the middle. For speech and castanets the improved SMR is
   lower in every region (by 1.8–3.8 dB on average), so the mean does not show the cause
   clearly; the allocation works band by band and frame by frame, and a mean over all
   frames does not tell the whole story. I did not test this cause on its own.
5. **Quiet parts got worse too.** For harpsichord, in the quieter half of the 21 ms
   segments the improved PAM is 3.8–4.4 dB worse (segmental SNR) at 32–64 kb/s; in the
   louder half it is about the same.

![Spectrograms of harpsichord at 48 kb/s](figures/spectrogram_compare.png)

*Figure 7. Harpsichord at 48 kb/s: original, baseline PAM and improved PAM (same colour
scale, 0–24 kHz). The dashed box is 10–16 kHz. With the improved PAM fewer high bands
get bits, so more of the box is empty. The 0-bit shares are read from the `.bin` files.*

### 6.4 SNR and ViSQOL do not agree

*Table 5. Cases where SNR and ViSQOL give a different answer.*

| File | Rate | SNR Δ | ViSQOL Δ | What happens |
|---|---|---|---|---|
| speech | 32 | +0.93 dB | −0.144 | **opposite**: SNR says better, ViSQOL says worse |
| speech | 48–160 | +0.86 to +1.34 dB | −0.07 to +0.05 | SNR better at every rate; ViSQOL sees no clear change |
| harpsichord | 32–64 | −0.13 to +0.43 dB | −0.11 to −0.32 | SNR sees no change; ViSQOL clearly worse |
| castanets | 48 | +0.36 dB | −0.193 | SNR sees no change; ViSQOL worse |

SNR follows the energy, and 89–91 % of the energy of speech and harpsichord is below
2 kHz (71 % for castanets). The improved PAM gives more bits there, so SNR goes up or
stays the same. The 10–16 kHz bands hold only 1–4 % of the energy, so SNR almost does not
see their damage. ViSQOL compares a time–frequency picture (like a spectrogram), and LSD
gives every frequency the same weight, so both see it. LSD was worse in all five cases
where ViSQOL is clearly worse.

### 6.5 ABX listening test

In an ABX test you hear A, B and X. A and B are the two versions; X is the same as one of
them, chosen at random. You say which one X is. If you can not hear a difference, you are
right only about half of the time.

- Page: `abx/index.html` (blind: A/B order random in each group, X random in each trial,
  group order random, no file names, no feedback until the end).
- One listener (me), Audio-Technica ATH-M50X headphones, 10 trials per group.
- Rule written before the test: "heard" only if p < 0.05 (one-sided exact binomial test),
  that is, at least 9 of 10 right. With a Bonferroni correction for 3 groups the limit is
  still 9 of 10.

*Table 6. ABX results (`results/abx.md`).*

| Order | Case | Right | p (one-sided) | Result | ViSQOL Δ |
|---|---|---|---|---|---|
| 1 | speech 32 kb/s | 2 / 10 | 0.989 | no clear evidence of a difference | −0.144 |
| 2 | castanets 48 kb/s | 5 / 10 | 0.623 | no clear evidence of a difference | −0.193 |
| 3 | harpsichord 48 kb/s | 7 / 10 | 0.172 | no clear evidence of a difference | −0.320 |

I could not hear the difference in any case (14 of 30 right in total). This does not show
that ViSQOL is wrong; it shows that the drop is too small for me to hear in this test.
Observations after the test (not part of the rule, so not evidence): harpsichord has the
largest ViSQOL drop and the most right answers; speech has only 2 of 10, mostly because I
often chose "A" (guessing 2 or fewer has a two-sided p of 0.11); the improved speech file is
0.32 dB louder (outputs are not normalized), but this did not help.

## 7. Listening observations

*Table 7. Every required condition of my codec (3 files × 64, 96, 128 kb/s × 2 PAMs).
File size is the real `.bin` size, so the header, side information and padding are
included. Compression ratio = 768 kb/s / actual rate. "Improved vs baseline" uses ViSQOL:
a difference of 0.1 MOS or more is better or worse, a smaller one is no clear change.
Listening: informal and **not blind**, one listener (me), Audio-Technica ATH-M50X headphones.
Limitations: the top of the coded band (median over frames; higher bands get no bits) and
the share of the file that is side information.*

| Source | PAM | Target (kb/s) | File size (bytes) | Actual (kb/s) | Compression ratio | ViSQOL | Improved vs baseline | What I hear | Limitations |
|---|---|---|---|---|---|---|---|---|---|
| speech | baseline | 64 | 80000 | 64.00 | 12.0 : 1 | 3.806 | reference | Sounds the same as the original to me. | Top coded band ≈ 11.2 kHz; side info 27 % |
| speech | improved | 64 | 80000 | 64.00 | 12.0 : 1 | 3.821 | no clear change (+0.015) | Same as baseline. I hear no difference. | Top coded band ≈ 11.2 kHz; side info 27 % |
| speech | baseline | 96 | 120000 | 96.00 | 8.0 : 1 | 4.100 | reference | Same as the original. | Top coded band ≈ 12.8 kHz; side info 19 % |
| speech | improved | 96 | 120000 | 96.00 | 8.0 : 1 | 4.104 | no clear change (+0.004) | Same as baseline. | Top coded band ≈ 12.8 kHz; side info 19 % |
| speech | baseline | 128 | 160000 | 128.00 | 6.0 : 1 | 4.250 | reference | Same as the original. | Top coded band ≈ 14.2 kHz; side info 15 % |
| speech | improved | 128 | 160000 | 128.00 | 6.0 : 1 | 4.299 | no clear change (+0.049) | Same as baseline. | Top coded band ≈ 14.2 kHz; side info 15 % |
| harpsichord | baseline | 64 | 80000 | 64.00 | 12.0 : 1 | 4.209 | reference | Same as the original. The sound is bright (at 32 kb/s it is dull). | Top coded band ≈ 12.0 kHz; side info 25 % |
| harpsichord | improved | 64 | 80000 | 64.00 | 12.0 : 1 | 4.066 | **worse** (−0.143) | Same as baseline. | Top coded band ≈ 11.2 kHz; side info 25 % |
| harpsichord | baseline | 96 | 120000 | 96.00 | 8.0 : 1 | 4.349 | reference | Same as the original. | Top coded band ≈ 13.5 kHz; side info 18 % |
| harpsichord | improved | 96 | 120000 | 96.00 | 8.0 : 1 | 4.336 | no clear change (−0.014) | Same as baseline. | Top coded band ≈ 13.5 kHz; side info 18 % |
| harpsichord | baseline | 128 | 160000 | 128.00 | 6.0 : 1 | 4.428 | reference | Same as the original. | Top coded band ≈ 14.2 kHz; side info 14 % |
| harpsichord | improved | 128 | 160000 | 128.00 | 6.0 : 1 | 4.428 | no clear change (−0.000) | Same as baseline. | Top coded band ≈ 14.2 kHz; side info 14 % |
| castanets (held-out) | baseline | 64 | 80000 | 64.00 | 12.0 : 1 | 3.911 | reference | Same as the original. The hits are bright and strong (at 32 kb/s they are dull and soft). | Top coded band ≈ 10.5 kHz; side info 27 % |
| castanets (held-out) | improved | 64 | 80000 | 64.00 | 12.0 : 1 | 3.849 | no clear change (−0.063) | Same as baseline. | Top coded band ≈ 10.5 kHz; side info 27 % |
| castanets (held-out) | baseline | 96 | 120000 | 96.00 | 8.0 : 1 | 4.146 | reference | Same as the original. | Top coded band ≈ 13.5 kHz; side info 19 % |
| castanets (held-out) | improved | 96 | 120000 | 96.00 | 8.0 : 1 | 4.179 | no clear change (+0.033) | Same as baseline. | Top coded band ≈ 13.5 kHz; side info 19 % |
| castanets (held-out) | baseline | 128 | 160000 | 128.00 | 6.0 : 1 | 4.285 | reference | Same as the original. | Top coded band ≈ 14.2 kHz; side info 15 % |
| castanets (held-out) | improved | 128 | 160000 | 128.00 | 6.0 : 1 | 4.317 | no clear change (+0.032) | Same as baseline. | Top coded band ≈ 14.2 kHz; side info 15 % |

At 64, 96 and 128 kb/s, I could not hear a difference from the original for any source.
I also could not hear a difference between the baseline and improved PAM. This agrees with
ViSQOL, where the two models differ by less than 0.15 at 64 kb/s and less than 0.05 at 96
and 128 kb/s. It also agrees with the blind ABX test (Section 6.5): even at 32 and 48 kb/s,
where the ViSQOL drops are the largest, I could not tell the two models apart (14 of 30 right).

To check that I could hear coding problems at all, I also listened at 32 kb/s. There,
speech has clear hiss, the harpsichord sounds dull, and the castanet hits sound dull and
soft. At 64 kb/s these problems are gone: the harpsichord is bright again, and the castanet
hits are bright and strong, as if the gain was turned up. The gain did not change (the
estimated gain is within ±0.5 dB at every rate); what comes back is the high band. The dull
sound at 32 kb/s matches the data: at low rates the high bands get no bits. The coded
bandwidth is only 6.2–8.2 kHz at 32 kb/s, but 10.5–12.0 kHz at 64 kb/s. (The RMS level at
32 kb/s is 0.6–1.0 dB below the original only because these empty bands are missing.)

These were informal, non-blind observations by one listener with headphones.

## 8. Rate discrepancies

**My codec hits the target exactly.** All 36 files have exactly the target size
(for example 40000 bytes at 32 kb/s = 32000 × 10 / 8). The actual rate is computed from the
real file size, with the header, side information and padding included. This works because
of the bit reservoir: the budget per frame is (target × duration − header − bits of silent
frames) / frames with sound, and bits that a frame does not use go to the next frame. Only
fewer than 8 bits can be lost, in the padding at the end.

**But a large part of the bits is side information.** Every frame always sends
49 × 4 = 196 bits of allocation codes, plus 6 bits for each band that has bits. At low
rates this is a large share:

*Table 8. Share of the file that is header + allocation codes + scalefactors (mean of the six files at each rate).*

| Rate (kb/s) | 32 | 48 | 64 | 96 | 128 | 160 |
|---|---|---|---|---|---|---|
| Side information | 43.6 % | 32.4 % | 26.1 % | 18.9 % | 14.6 % | 11.9 % |

At 32 kb/s almost half of the file is not audio values. This hurts both PAMs equally, but
it is one reason why both are far below the anchors at low rates.

**The anchors do not hit the target.** ffmpeg was run with `-b:a` and default settings;
the actual rate includes the container (MP4 or Ogg). AAC was 8.2 % below to 4.6 % above the
target; Opus was 1.8 % below to 6.4 % above. For harpsichord, AAC used 6.5–8.2 % *fewer*
bits than my codec and still scored much higher. So the comparison with the anchors at
"the same target" is only approximate, but the rate difference does not explain the
quality gap.

## 9. Limitations

- **Test material.** One 10-second mono excerpt per type of sound. The results may not hold
  for other music or other speakers.
- **ViSQOL is a model**, not real listeners. Small differences (< 0.1) may not be audible.
- **The ABX test is small.** One listener, 10 trials per case, no short loops. A listener
  who is really right 70 % of the time would pass (9 or 10 right) only 15 % of the time.
  So "no clear evidence" does not mean "no difference".
- **The listening notes in Section 7 are informal.** They are not blind, and there is only
  one listener (me).
- **The codec is simple.** No entropy coding (side information is 44 % of the file at
  32 kb/s), no noise filling, no block switching (long windows only, so castanets can get
  pre-echo), no temporal noise shaping.
- **PAM details.** The level calibration (full-scale sine = 96 dB SPL) is an assumption. The
  band allowance uses the minimum of the curve in each band, which is safe but strict in
  wide bands.
- **Anchors** exist only at 64, 96 and 128 kb/s, and their actual rates differ from the target.
- **The held-out file has been used.** Castanets was run once, after the freeze. Any PAM
  change from now on would be made after seeing it.

## 10. Future work

1. **Limit the high-frequency noise maskers.** The failure comes from one noise masker
   that carries the total power of a wide critical band. Possible fixes: use the mean
   power per bin of the band instead of the total, cap the noise masker at the level of
   the strongest bin in the band, or split the wide bands above 10 kHz. The goal is to keep
   the gain near tones (2–5 kHz) without taking bits from 10–16 kHz.
2. **Add noise filling.** For a band with 0 bits, send its energy (a few bits) and let the
   decoder fill it with noise at that level. This removes the "holes" that LSD and ViSQOL
   punish, and it would help both PAMs at 32–64 kb/s. The file format would change in the
   same way for both PAMs, so the comparison stays fair.
3. **Spend fewer bits on side information.** Code the allocation codes and scalefactors as
   differences from the band below or from the last frame, with a Huffman code. At 32 kb/s
   this could free a large part of the 44 % side information for audio values.

**Testing these ideas needs new held-out material.** Castanets has now been seen, so it
can no longer show if a change works on sound that was not used to design it. A fair test
needs new excerpts (for example other EBU SQAM tracks) that are chosen and frozen before
the change is tuned on speech and harpsichord, and a larger listening test with more
listeners and trials.

## 11. Conclusion

I built a complete AAC-style codec in Python: MDCT with perfect reconstruction, 49
scalefactor bands, a uniform quantizer, a greedy NMR bit allocation with a bit reservoir,
and a decoder that needs only the `.bin` file. The real bit rate, measured from the file
size, is exactly the target.

The improved PAM, with MPEG-1 Model 1 tonal and noise maskers, **did not meet the
hypothesis**. It was worse by ViSQOL at 32–64 kb/s (−0.11 to −0.32 MOS for harpsichord)
and about the same at 96–160 kb/s. It did what I expected near tones, but bits moved away
from the bands above 5 kHz, the error in 10–16 kHz grew and the coded bandwidth got smaller.
A likely cause is its critical-band noise maskers, which carry the total power of wide
high bands. SNR could not see this; ViSQOL and LSD could.
In a small blind ABX test I could not hear the difference, and at 64–128 kb/s I could not
hear either model differ from the original. So the change is a small loss by ViSQOL, not a
gain, and the loss is hard to hear. The main lesson is that a PAM must be judged by where it sends the bits, not
only by how its masking curve looks near tones.

## 12. Use of AI

I used an AI coding assistant (Claude Code, by Anthropic) in this project, as the
assignment allows. I am responsible for the results in this report.

**What the AI did**

- It wrote most of the code: the codec, the tests, the scripts, the figures and the two
  web pages (ABX test and demo).
- It followed a list of fixed rules that I wrote before the work started (`CLAUDE.md`):
  the MDCT settings, no existing encoder in the codec, a decoder that reads only the `.bin`
  file, a fair comparison where only the PAM changes, and castanets as the held-out file.
- It ran the experiments and drafted the tables, the notes and this report.

**What I did and checked**

- I set the goals and the rules, chose the PAM improvement, and asked for the hypothesis
  and its pass/fail rules to be written and committed before the full test.
- I ran ViSQOL in MATLAB, did the blind ABX test, and wrote the listening notes in
  Section 7. The ABX and listening results come from my own ears, not from the AI.
- I did not take the AI's word for the results. They rest on checks that anyone can run
  again: automatic tests (for example perfect reconstruction for many signal lengths,
  decoding in a new process without the original audio, and no external encoder in the
  codec), bit rates read from the real file sizes, and `scripts/reproduce.py`, which makes
  every table and figure again and gives the same files.
- I decided what to publish (only decoded audio, with the EBU attribution) and had the
  repository checked for original audio and personal information before it went public.

## References

1. ISO/IEC 11172-3:1993. *Coding of moving pictures and associated audio for digital storage
   media at up to about 1,5 Mbit/s — Part 3: Audio* (psychoacoustic model 1).
2. ISO/IEC 14496-3. *Coding of audio-visual objects — Part 3: Audio* (AAC scalefactor band tables).
3. J. P. Princen and A. B. Bradley, "Analysis/synthesis filter bank design based on time
   domain aliasing cancellation," *IEEE Trans. ASSP*, 34(5), 1986.
4. E. Terhardt, "Calculating virtual pitch," *Hearing Research*, 1, 1979.
5. M. R. Schroeder, B. S. Atal and J. L. Hall, "Optimizing digital speech coders by exploiting
   masking properties of the human ear," *J. Acoust. Soc. Am.*, 66(6), 1979.
6. E. Zwicker and E. Terhardt, "Analytical expressions for critical-band rate and critical
   bandwidth as a function of frequency," *J. Acoust. Soc. Am.*, 68(5), 1980.
7. T. Painter and A. Spanias, "Perceptual coding of digital audio," *Proc. IEEE*, 88(4), 2000.
8. M. Chinen et al., "ViSQOL v3: An open source production ready objective speech and audio
   metric," *QoMEX*, 2020.
9. EBU Tech 3253, *Sound Quality Assessment Material recordings for subjective tests* (SQAM).

---

Code, data and the interactive demo: see `README.md`. All tables in this report come from
files in `results/`; all figures are in `figures/`. Nothing in the PAM was changed after
the freeze tag `pam-freeze` (commit `3804525`, formerly `eb4d7c6`).
