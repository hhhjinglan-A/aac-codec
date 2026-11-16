# ABX listening test: baseline PAM vs improved PAM

Made by `scripts/abx_summary.py` from `results/abx/*.json` (downloaded from
`abx/index.html`). Do not edit by hand.

## Rule (written before the test)

- 3 groups, 10 trials each. Group order random; A/B random in each
  group; X random in each trial. File names are not shown.
- If the listener can not hear a difference, each answer is a guess (chance 0.5).
- p = chance of this many or more right answers by guessing (one-sided exact binomial test).
  p < 0.05 means "heard a difference": at least 9 of 10 right.
- Bonferroni for 3 groups (p < 0.017) needs 9 of 10, the same limit.
- "No clear evidence" is not proof of no difference. With only 10 trials,
  only a difference that is quite easy to hear can pass.

## Result: `abx_20261115-2313.json`

- finished 2026-11-16T04:13:25.419Z; equipment: Audio-Technica ATH-M50X; browser audio rate 48000 Hz

| Order | Source | Rate | Right | p (one-sided) | Result | ViSQOL improved - baseline |
|---|---|---|---|---|---|---|
| 1 | speech | 32 kb/s | 2 / 10 | 0.989 | no clear evidence of a difference | -0.144 |
| 2 | castanets | 48 kb/s | 5 / 10 | 0.623 | no clear evidence of a difference | -0.193 |
| 3 | harpsichord | 48 kb/s | 7 / 10 | 0.172 | no clear evidence of a difference | -0.320 |

## Level of the two versions

The outputs are not normalized. A level difference could help the listener.

| Group | baseline (dBFS) | improved (dBFS) | improved - baseline |
|---|---|---|---|
| speech_32k | -23.07 | -22.76 | +0.32 dB |
| harpsichord_48k | -33.11 | -33.08 | +0.03 dB |
| castanets_48k | -32.21 | -32.16 | +0.05 dB |

## Notes from the listener (as written)

### `abx_20261115-2313.json`: speech 32 kb/s (A = improved, B = baseline)

| Trial | X was | Answer | Right | Plays A/B/X | Note |
|---|---|---|---|---|---|
| 1 | A (improved) | B | no | 5/5/2 | In fact, the listening experience is quite similar, but it feels very much like B. |
| 2 | B (baseline) | A | no | 5/3/5 |  |
| 3 | A (improved) | A | yes | 8/7/10 | This sounds the same as A and B. |
| 4 | A (improved) | B | no | 7/2/7 |  |
| 5 | B (baseline) | A | no | 4/2/5 |  |
| 6 | A (improved) | B | no | 7/7/7 |  |
| 7 | B (baseline) | A | no | 5/4/8 |  |
| 8 | B (baseline) | A | no | 2/2/3 |  |
| 9 | B (baseline) | A | no | 3/2/2 |  |
| 10 | A (improved) | A | yes | 4/2/6 |  |

### `abx_20261115-2313.json`: castanets 48 kb/s (A = baseline, B = improved)

| Trial | X was | Answer | Right | Plays A/B/X | Note |
|---|---|---|---|---|---|
| 1 | B (improved) | B | yes | 1/2/2 |  |
| 2 | B (improved) | B | yes | 4/3/3 |  |
| 3 | B (improved) | A | no | 1/1/2 |  |
| 4 | A (baseline) | A | yes | 7/5/8 |  |
| 5 | A (baseline) | B | no | 3/3/6 |  |
| 6 | B (improved) | B | yes | 12/12/25 |  |
| 7 | A (baseline) | A | yes | 3/4/4 |  |
| 8 | A (baseline) | B | no | 4/3/6 |  |
| 9 | B (improved) | A | no | 3/3/4 |  |
| 10 | B (improved) | A | no | 1/1/2 |  |

### `abx_20261115-2313.json`: harpsichord 48 kb/s (A = baseline, B = improved)

| Trial | X was | Answer | Right | Plays A/B/X | Note |
|---|---|---|---|---|---|
| 1 | B (improved) | B | yes | 1/1/1 |  |
| 2 | A (baseline) | A | yes | 1/1/1 |  |
| 3 | A (baseline) | B | no | 3/2/4 |  |
| 4 | A (baseline) | A | yes | 2/2/4 |  |
| 5 | A (baseline) | A | yes | 2/1/3 |  |
| 6 | A (baseline) | B | no | 2/3/4 |  |
| 7 | A (baseline) | A | yes | 2/3/2 |  |
| 8 | A (baseline) | B | no | 3/2/3 |  |
| 9 | A (baseline) | A | yes | 2/2/4 |  |
| 10 | A (baseline) | A | yes | 2/2/2 |  |
