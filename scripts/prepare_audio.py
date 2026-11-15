"""Prepare the test audio for the codec.

This script reads the raw files in audio_raw/. For each file it:
  1. prints the original sample rate, channels, bit depth and length,
  2. keeps only the first 10 seconds,
  3. mixes all channels into one channel (mono), using float numbers,
  4. changes the sample rate to 48000 Hz if it is not 48000 Hz,
  5. checks for clipping, then saves a 16-bit PCM WAV file in audio_in/.

Each output file has exactly 480000 samples (10 s at 48 kHz).

castanets.wav is the HELD-OUT final test file.
Do not use it to make any choice when you tune the PAM.

Run:
    .venv/bin/python scripts/prepare_audio.py
"""

import sys
from math import gcd
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

# ---- Paths -----------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "audio_raw"
OUT_DIR = ROOT / "audio_in"

FILES = ["speech.wav", "harpsichord.wav", "castanets.wav"]
HELD_OUT = {"castanets.wav"}  # final test only, never for tuning

# ---- Target format ---------------------------------------------------------
TARGET_FS = 48000
SECONDS = 10
TARGET_LEN = TARGET_FS * SECONDS  # 480000 samples

# soundfile reads a 16-bit sample as (value / 32768).
# So the float range that fits in 16 bits is [-1.0, 32767/32768].
INT16_SCALE = 32768.0
FLOAT_MAX = 32767.0 / 32768.0
FLOAT_MIN = -1.0

# If a file would clip, we turn the whole file down so the peak is at this level.
SAFE_PEAK_DBFS = -0.1

# Bit depth for each soundfile "subtype" name.
BIT_DEPTH = {
    "PCM_U8": "8-bit int",
    "PCM_S8": "8-bit int",
    "PCM_16": "16-bit int",
    "PCM_24": "24-bit int",
    "PCM_32": "32-bit int",
    "FLOAT": "32-bit float",
    "DOUBLE": "64-bit float",
}


def to_dbfs(value):
    """Change a linear level (1.0 = full scale) into dBFS."""
    if value <= 0:
        return float("-inf")
    return 20.0 * np.log10(value)


def print_raw_info(path):
    """Print the format of one raw file and return its soundfile info."""
    info = sf.info(str(path))
    depth = BIT_DEPTH.get(info.subtype, info.subtype)
    print(f"  sample rate : {info.samplerate} Hz")
    print(f"  channels    : {info.channels}")
    print(f"  bit depth   : {depth} ({info.subtype})")
    print(f"  length      : {info.duration:.3f} s ({info.frames} samples per channel)")
    return info


def read_first_seconds(path, info):
    """Read the first SECONDS seconds as float64, shape (samples, channels)."""
    n = SECONDS * info.samplerate
    if info.frames < n:
        raise ValueError(f"{path.name} is shorter than {SECONDS} s")
    x, _ = sf.read(str(path), frames=n, dtype="float64", always_2d=True)
    return x


def to_mono(x):
    """Average all channels into one channel. Input shape (samples, channels)."""
    return x.mean(axis=1)


def resample_to_target(x, fs_in):
    """Resample a 1-D signal from fs_in to TARGET_FS. Return (signal, up, down)."""
    if fs_in == TARGET_FS:
        return x, 1, 1
    g = gcd(TARGET_FS, fs_in)
    up = TARGET_FS // g     # 160 for 44100 -> 48000
    down = fs_in // g       # 147 for 44100 -> 48000
    return resample_poly(x, up, down), up, down


def fix_length(x, n):
    """Cut or zero-pad x so it has exactly n samples. Return (signal, change)."""
    change = n - len(x)
    if change < 0:
        x = x[:n]
    elif change > 0:
        x = np.concatenate([x, np.zeros(change)])
    return x, change


def check_clipping(x):
    """Check if x fits in 16 bits. If not, turn the whole signal down.

    Return (signal, number_of_clipped_samples, gain_in_dB).
    """
    n_clip = int(np.sum((x > FLOAT_MAX) | (x < FLOAT_MIN)))
    if n_clip == 0:
        return x, 0, 0.0
    peak = np.max(np.abs(x))
    gain = 10.0 ** (SAFE_PEAK_DBFS / 20.0) / peak
    return x * gain, n_clip, to_dbfs(gain)


def to_int16(x):
    """Change float samples (full scale = 1.0) into 16-bit integers.

    No dither: the rounding error is about -101 dBFS,
    which is far below the noise that the codec will add.
    """
    y = np.round(x * INT16_SCALE)
    return np.clip(y, -32768, 32767).astype(np.int16)


def verify_output(path):
    """Read the saved file back and check its format."""
    info = sf.info(str(path))
    ok = (
        info.samplerate == TARGET_FS
        and info.channels == 1
        and info.subtype == "PCM_16"
        and info.frames == TARGET_LEN
    )
    return ok, info


def process(name):
    """Prepare one file. Return a dict with the results for the summary."""
    src = RAW_DIR / name
    dst = OUT_DIR / name
    tag = "  [HELD-OUT final test file: do not use for tuning]" if name in HELD_OUT else ""
    print(f"\n=== {name}{tag}")

    print("Original file:")
    info = print_raw_info(src)

    # Step 2: first 10 seconds.
    x = read_first_seconds(src, info)
    src_full_scale = int(np.sum(np.abs(x) >= FLOAT_MAX))

    # Step 3: mono (float average, so no integer overflow).
    x = to_mono(x)

    # Step 4: resample.
    x, up, down = resample_to_target(x, info.samplerate)
    x, len_change = fix_length(x, TARGET_LEN)

    # Step 5: clipping check, then save.
    peak_before = np.max(np.abs(x))
    x, n_clip, gain_db = check_clipping(x)
    pcm = to_int16(x)
    OUT_DIR.mkdir(exist_ok=True)
    sf.write(str(dst), pcm, TARGET_FS, subtype="PCM_16")

    ok, out_info = verify_output(dst)
    peak_out = np.max(np.abs(pcm.astype(np.float64))) / INT16_SCALE
    rms_out = np.sqrt(np.mean((pcm.astype(np.float64) / INT16_SCALE) ** 2))

    print("Processing:")
    print(f"  kept        : first {SECONDS} s = {SECONDS * info.samplerate} samples per channel")
    print(f"  mono        : averaged {info.channels} channel(s) in float64")
    if (up, down) == (1, 1):
        print(f"  resample    : not needed (already {TARGET_FS} Hz)")
    else:
        print(f"  resample    : {info.samplerate} -> {TARGET_FS} Hz (up={up}, down={down})")
    print(f"  length fix  : {len_change:+d} samples")
    print(f"  source full-scale samples (first {SECONDS} s): {src_full_scale}")
    print(f"  peak before save : {to_dbfs(peak_before):.2f} dBFS")
    if n_clip == 0:
        print("  clipping    : none")
    else:
        print(f"  clipping    : {n_clip} samples over full scale -> "
              f"gain {gain_db:.2f} dB applied to the whole file")
    print("Output file:")
    print(f"  path        : {dst.relative_to(ROOT)}")
    print(f"  format      : {out_info.samplerate} Hz, {out_info.channels} ch, "
          f"{out_info.subtype}, {out_info.frames} samples")
    print(f"  peak / RMS  : {to_dbfs(peak_out):.2f} / {to_dbfs(rms_out):.2f} dBFS")
    print(f"  check       : {'OK' if ok else 'FAILED'}")

    return {
        "name": name,
        "fs_in": info.samplerate,
        "ch_in": info.channels,
        "depth_in": BIT_DEPTH.get(info.subtype, info.subtype),
        "dur_in": info.duration,
        "frames_out": out_info.frames,
        "peak_out": to_dbfs(peak_out),
        "gain_db": gain_db,
        "ok": ok,
        "held_out": name in HELD_OUT,
    }


def main():
    missing = [f for f in FILES if not (RAW_DIR / f).exists()]
    if missing:
        print(f"Missing files in {RAW_DIR}: {', '.join(missing)}")
        return 1

    results = [process(name) for name in FILES]

    print("\n=== Summary")
    head = f"{'file':<16}{'in format':<32}{'in length':>11}{'out samples':>13}{'peak':>10}{'gain':>8}  check"
    print(head)
    print("-" * len(head))
    for r in results:
        fmt = f"{r['fs_in']} Hz, {r['ch_in']} ch, {r['depth_in']}"
        name = r["name"] + (" *" if r["held_out"] else "")
        print(f"{name:<16}{fmt:<32}{r['dur_in']:>9.2f} s{r['frames_out']:>13}"
              f"{r['peak_out']:>7.2f} dB{r['gain_db']:>6.2f} dB  {'OK' if r['ok'] else 'FAILED'}")
    print("* held-out final test file: do not use it to tune the PAM")

    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
