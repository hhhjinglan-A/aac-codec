"""Encoder: 48 kHz mono WAV -> .bin file.

Usage:
    python encode.py input.wav output.bin --kbps 64 --model baseline

Steps for each frame:
  1. MDCT of the frame (2048 samples -> 1024 coefficients).
  2. PAM on the same 2048 samples -> SMR per band.
  3. Greedy bit allocation, with a bit reservoir.
  4. Scalefactors + quantization.
  5. Write the frame into the bitstream.
"""

import argparse
import importlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from codec import mdct  # noqa: E402
from codec.allocation import BitReservoir, allocate  # noqa: E402
from codec.bitstream import HEADER_BITS, BitWriter, Header, write_frame, write_header  # noqa: E402
from codec.constants import FS, REFERENCE_KBPS  # noqa: E402
from codec.quantize import quantize_frame  # noqa: E402

# Model name -> module. Both modules have analyze(frame) and MODEL_ID.
MODELS = {
    "baseline": "codec.pam_baseline",
    "improved": "codec.pam_improved",
}


def load_model(name):
    """Import the PAM module for this model name."""
    module_name = MODELS[name]
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as err:
        if err.name == module_name:
            raise SystemExit(f"model '{name}' is not written yet ({module_name})")
        raise


def read_wav(path):
    """Read a 48 kHz mono WAV as float64 in [-1, 1]."""
    x, fs = sf.read(str(path), dtype="float64")
    if fs != FS:
        raise SystemExit(f"{path}: sample rate is {fs} Hz, the codec needs {FS} Hz")
    if x.ndim != 1:
        raise SystemExit(f"{path}: the codec needs mono audio")
    return x


def encode_signal(x, kbps, model="baseline"):
    """Encode a mono float signal. Returns the .bin file content as bytes."""
    pam = load_model(model)
    frames = mdct.frame_signal(x)
    coeffs = mdct.mdct_frames(frames)
    num_frames = len(frames)

    writer = BitWriter()
    write_header(writer, Header(sample_rate=FS, num_samples=len(x), num_frames=num_frames,
                                target_kbps=kbps, model_id=pam.MODEL_ID))
    # Silent frames (all MDCT values are 0) only need the allocation codes.
    silent = np.all(coeffs == 0.0, axis=1)
    reservoir = BitReservoir(kbps, len(x), silent, HEADER_BITS)

    for t in range(num_frames):
        smr_db = pam.analyze(frames[t]).smr_db
        alloc = allocate(coeffs[t], smr_db, reservoir.budget(t))
        q_bands = quantize_frame(coeffs[t], alloc.bits, alloc.sf_idx)
        write_frame(writer, alloc.bits, alloc.sf_idx, q_bands)
        reservoir.spend(t, alloc.used_bits)

    return writer.to_bytes()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Encode a 48 kHz mono WAV file.")
    parser.add_argument("input", help="input .wav file (48 kHz, mono)")
    parser.add_argument("output", help="output .bin file")
    parser.add_argument("--kbps", type=int, default=128, help="target bit rate in kb/s")
    parser.add_argument("--model", choices=sorted(MODELS), default="baseline", help="PAM to use")
    args = parser.parse_args(argv)

    x = read_wav(args.input)
    data = encode_signal(x, args.kbps, args.model)
    Path(args.output).write_bytes(data)

    size = os.path.getsize(args.output)
    duration = len(x) / FS
    actual_kbps = size * 8 / duration / 1000
    print(f"{args.input} -> {args.output}")
    print(f"  model {args.model}, target {args.kbps} kb/s, actual {actual_kbps:.2f} kb/s "
          f"({100 * (actual_kbps / args.kbps - 1):+.2f} %)")
    print(f"  file size {size} bytes, duration {duration:.3f} s, "
          f"compression ratio {REFERENCE_KBPS / actual_kbps:.2f} : 1")
    return 0


if __name__ == "__main__":
    np.seterr(all="raise", under="ignore")
    sys.exit(main())
