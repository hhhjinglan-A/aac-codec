"""Decoder: .bin file -> 48 kHz mono 16-bit WAV.

Usage:
    python decode.py input.bin output.wav

The decoder reads ONLY the .bin file. Everything it needs (sample rate,
length, number of frames, bits, scalefactors, values) is inside the file.
It does not import the PAM or the bit allocation modules.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from codec.bitstream import BitReader, read_frame, read_header  # noqa: E402
from codec.constants import NUM_COEFFS  # noqa: E402
from codec.mdct import mdct_synthesis, num_frames  # noqa: E402
from codec.quantize import dequantize_frame  # noqa: E402


def decode_bytes(data):
    """Decode the content of a .bin file.

    Returns (signal, header). signal is float64, shape (num_samples,).
    """
    reader = BitReader(data)
    header = read_header(reader)
    if header.num_frames != num_frames(header.num_samples):
        raise ValueError("header: frame count does not match the sample count")
    coeffs = np.zeros((header.num_frames, NUM_COEFFS))
    for t in range(header.num_frames):
        bits, sf_idx, q_bands = read_frame(reader)
        coeffs[t] = dequantize_frame(bits, sf_idx, q_bands)
    if reader.bits_left >= 8:
        raise ValueError("extra data after the last frame")
    return mdct_synthesis(coeffs, header.num_samples), header


def to_pcm16(x):
    """Float in [-1, 1] -> int16, with clipping."""
    return np.clip(np.round(x * 32768.0), -32768, 32767).astype(np.int16)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Decode a .bin file to WAV.")
    parser.add_argument("input", help="input .bin file")
    parser.add_argument("output", help="output .wav file")
    args = parser.parse_args(argv)

    x, header = decode_bytes(Path(args.input).read_bytes())
    pcm = to_pcm16(x)
    clipped = int(np.sum(np.abs(np.round(x * 32768.0)) > 32767))
    sf.write(args.output, pcm, header.sample_rate, subtype="PCM_16")
    print(f"{args.input} -> {args.output}: {header.num_samples} samples, "
          f"{header.sample_rate} Hz, model id {header.model_id}, clipped samples {clipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
