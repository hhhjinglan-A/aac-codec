# Conclusion: improved PAM vs baseline PAM

Written on 2026-11-15, after the ViSQOL run. The ABX listening test section was
added the same day, after the test.
The hypothesis and the rules in `results/hypothesis.md` were written before
the run. They are not changed.

- All numbers: `results/pam_comparison.md` (made by `scripts/compare_pams.py`).
- Listening test: `results/abx.md` (made by `scripts/abx_summary.py` from `results/abx/*.json`).
- Figure: `figures/pam_difference.png`. Rate-quality plots: `figures/rate_quality_*.png`.
- The PAM was frozen at commit `3804525` (tag `pam-freeze`) and was not changed after that.

## Short answer

The improved PAM did **not** make my codec better.
By ViSQOL it is worse at low bit rates (32 - 64 kb/s) and about the same at
96 - 160 kb/s. None of the three rules in the hypothesis is met.

In a blind ABX listening test (one listener, 10 trials per group) I could not
hear a difference between the two PAMs in any of the three groups. So the drop
that ViSQOL shows is not easy to hear.

## Result for each file

ViSQOL difference = improved - baseline (MOS). A difference below 0.1 is marked
*small, may not be noticeable*.

| File | 32 | 48 | 64 | 96 | 128 | 160 | Overall |
|---|---|---|---|---|---|---|---|
| speech | **-0.144 worse** | -0.069 small | +0.015 small | +0.004 small | +0.049 small | +0.029 small | no clear change; worse at 32 kb/s |
| harpsichord | **-0.111 worse** | **-0.320 worse** | **-0.143 worse** | -0.014 small | -0.000 small | -0.001 small | worse at 32 - 64 kb/s; same above |
| castanets (held-out) | -0.056 small | **-0.193 worse** | -0.063 small | +0.033 small | +0.032 small | +0.017 small | mostly no change; worse at 48 kb/s |

The rules from `hypothesis.md`:

| Point | Rule | Result |
|---|---|---|
| 2: helps harpsichord at low rates | improved > baseline at 32, 48 and 64 kb/s | **Not supported.** It is the opposite: worse at all three rates. |
| 3: helps speech a little | improved >= baseline at most low rates | **Not supported.** Only 1 of 3 (64 kb/s, +0.015). |
| 4: small effect on castanets | difference < 0.1 at every rate | **Not supported**, but close: 5 of 6 rates are small. 48 kb/s is -0.193. |

These rules use ViSQOL, so the listening test below does not change them.

## Listening test (ABX)

In an ABX test you hear A, B and X. A and B are the two versions. X is the same as
A or as B, chosen at random. You say which one X is. If you can not hear a
difference, you are right only about half of the time.

- Page: `abx/index.html`. Result file: `results/abx/abx_20261115-2313.json`.
  Full tables and my notes for every trial: `results/abx.md`.
- One listener (me), on 2026-11-15, with Audio-Technica ATH-M50X headphones.
  The browser played the audio at 48 kHz, the same rate as the files.
- Blind: in each group, A and B are baseline and improved in a random order.
  X is random in every trial. The page shows no file names and no right or wrong
  answers until the end. The order of the groups is random too.
- The groups are the three clearest ViSQOL drops. The audio is the same decoded
  WAV files that ViSQOL scored (the SHA-256 of each file was checked after the test).
- Rule, written before the test: a group counts as "heard" only if p < 0.05
  (one-sided exact binomial test), that is, at least 9 of 10 right. With a
  Bonferroni correction for 3 groups the limit is still 9 of 10.

| Order | Group | Right | p (one-sided) | Result | ViSQOL improved - baseline |
|---|---|---|---|---|---|
| 1 | speech 32 kb/s | 2 / 10 | 0.989 | no clear evidence of a difference | -0.144 |
| 2 | castanets 48 kb/s | 5 / 10 | 0.623 | no clear evidence of a difference | -0.193 |
| 3 | harpsichord 48 kb/s | 7 / 10 | 0.172 | no clear evidence of a difference | -0.320 |

**What this means.** I could not hear the difference in any group. All three
scores are in the range that guessing gives (14 of 30 right in total, 47 %).
This does not show that ViSQOL is wrong. It shows that the drop ViSQOL measures
(0.14 - 0.32) was too small for me to hear in this test.

Things I noticed after the test. They are not part of the rule, so they are not
evidence:

- **Harpsichord** has the largest ViSQOL drop and also the most right answers
  (7 of 10). This fits the ViSQOL order, but guessing gives 7 or more right
  17 % of the time.
- **Speech** has only 2 of 10 right. Few right answers do not show a difference:
  guessing gives 2 or fewer 5.5 % of the time (two-sided p = 0.11). I chose "A" in
  7 of 10 trials, and when X was B I chose A every time (5 of 5). This looks more
  like guessing with a habit of choosing A than like a difference heard the wrong
  way round, but 10 trials can not tell. My notes say the versions sound "quite
  similar" and "the same".
- **Level:** improved speech is 0.32 dB louder than baseline (the outputs are not
  normalized). A level difference can help a listener, but the speech score
  (2 of 10) shows that it did not help here.
- **How I listened:** I always played the whole 10 seconds and never used a short
  loop. The first two groups took about 40 minutes each; harpsichord, the last
  group, took about 9 minutes. Tiredness may have played a part.

**Limits of this test.** It has one listener and 10 trials per group, so it can
only find a difference that is easy to hear. For example, a listener who is
really right 70 % of the time would pass (9 or 10 right) only 15 % of the time;
one who is right 90 % of the time would pass 74 % of the time. So "no clear
evidence" does not mean "no difference". A stronger test would use more
listeners and more trials, and short loops on the parts where ViSQOL and LSD
see the damage (the 10 - 16 kHz band and the quiet parts of harpsichord).

## Where SNR and ViSQOL do not agree

| File | Rate | SNR difference | ViSQOL difference | What is wrong |
|---|---|---|---|---|
| speech | 32 | +0.93 dB | -0.144 | **Opposite**: SNR says better, ViSQOL says worse. |
| speech | 48 - 160 | +0.86 to +1.34 dB | -0.07 to +0.05 | SNR says better at every rate; ViSQOL sees no clear change. |
| harpsichord | 32 - 64 | -0.13 to +0.43 dB | -0.11 to -0.32 | SNR sees no change; ViSQOL says clearly worse. |
| castanets | 48 | +0.36 dB | -0.193 | SNR sees no change (it even goes up a little); ViSQOL says worse. |

The other two measures help here:

- **Log-spectral distance (LSD)** got worse in all five cases where ViSQOL is clearly
  worse (by 0.25 - 0.77 dB). So LSD agrees with ViSQOL, and SNR does not.
- **Segmental SNR** agrees with ViSQOL for harpsichord (-1.7 to -2.2 dB at 32 - 64 kb/s),
  but not for speech (+0.7 dB at 32 kb/s) or castanets at 48 kb/s (+0.4 dB).

## Why: possible reasons (with the numbers that support them)

These are reasons that fit the measured data. They explain the ViSQOL numbers,
not something I could hear: in the ABX test above I could not hear the difference.
The numbers are in the "Why" section of `results/pam_comparison.md`.

1. **The PAM can only move bits.** The codec and the bit budget are the same, so the
   improved PAM only changes *which bands* get the bits. It moves bits **down**:
   to 0 - 2 kHz for speech, and to 2 - 5 kHz for harpsichord and castanets.
   The bits come from the bands above 5 kHz, mostly 10 - 16 kHz
   (for example harpsichord at 48 kb/s: -3.6 percentage points in 10 - 16 kHz).

2. **SNR follows the energy.** 89 - 91 % of the energy of speech and harpsichord is
   below 2 kHz (71 % for castanets). SNR adds the error over all samples, so it
   mostly measures the error below 2 kHz.
   - Speech got more bits below 2 kHz, so its SNR went up by about 1 dB.
   - Harpsichord got its extra bits in 2 - 5 kHz, which has only 5.5 % of the energy.
     So its SNR hardly moved.

3. **The high bands lost more than SNR can show.** My codec has no noise filling,
   so a band with 0 bits is a "hole" in the spectrum. With the improved PAM:
   - the error in 10 - 16 kHz is much larger: LSD there is worse by 1.8 - 2.5 dB
     (harpsichord and castanets at 48 and 64 kb/s);
   - the coded bandwidth is smaller: harpsichord at 48 kb/s 11.2 -> 9.0 kHz,
     speech at 32 kb/s 7.5 -> 6.8 kHz.

   These bands have only 1 - 4 % of the energy, so SNR almost does not see them.
   ViSQOL compares a time-frequency picture (like a spectrogram) of the two
   signals, so a missing or damaged high band lowers its score even when the
   band has little energy. LSD also gives every frequency the same weight,
   which is why it agrees with ViSQOL.

4. **Quiet parts got worse.** For harpsichord, in the quieter half of the 21 ms
   segments, the improved PAM is 3.8 - 4.4 dB worse (segmental SNR); in the louder
   half it is about the same. The quieter half has only 3.4 % of the energy, so
   full-band SNR does not see it. Segmental SNR gives every segment the same weight,
   so it does see it, and it agrees with ViSQOL. For speech the quiet half is also
   worse (-0.8 to -1.5 dB), but the loud half is better (+2.2 to +2.9 dB).

5. **Why the biggest drop is at 48 kb/s (32 kb/s for speech).** This looks like the
   rate where the top of the coded band is "on the edge". At lower rates, neither
   model codes much above 10 kHz. At higher rates, both have enough bits for it.
   For speech the edge is lower (about 7 kHz at 32 kb/s), so the drop is at 32 kb/s.
   This is my reading of the tables; I did not test it on its own.

6. **About point 1 of the hypothesis.** It is partly true. For harpsichord the
   improved PAM gives a higher SMR in 2 - 5 kHz (+1.2 dB on average), and the error
   there gets smaller (LSD 0.7 - 1.4 dB better). So it does give more bits near the
   tones. But the bits are taken from the high bands and the quiet parts, and
   ViSQOL says this trade is worse overall. The note written before the run
   (`hypothesis.md`: failed harmonics are merged into one noise masker that uses
   the total power of a critical band, and high critical bands are wide) is a likely
   cause of the higher threshold above 10 kHz. For castanets the mean SMR does not
   show this clearly, but the bits still left 10 - 16 kHz. The bit allocation works
   band by band and frame by frame, so a mean over all frames does not tell
   the whole story.

## Limits

- ViSQOL is a model, not real listeners. Differences below 0.1 are marked small.
  Three of the clear ones (speech 32, harpsichord 48 and castanets 48 kb/s) were
  checked with an ABX test, and I could not hear them. That test has only one
  listener and 10 trials per group, so it can only find differences that are easy
  to hear.
- There is only one 10-second excerpt for each type of sound.
- Both of my PAMs are far below the anchors. At about 64 kb/s my codec gets
  3.81 - 4.21 (ViSQOL), and ffmpeg AAC and libopus get 4.48 - 4.72. This gap is
  much larger than the difference between my two PAMs, so it probably comes from
  parts that my codec does not have (for example noise filling, block switching
  and entropy coding), not from the PAM.

## Castanets (held-out)

Castanets was used only for this final test. The PAM was not changed after the
freeze, and nothing here changes it. The ABX test on castanets was also done after
the freeze, and it did not lead to any change. If the PAM is changed now, the change would
be made after seeing the castanets results, so a new held-out file would be
needed for a fair test.
