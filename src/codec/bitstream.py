"""Read and write the .bin file, bit by bit.

File layout (all numbers are unsigned, most significant bit first):

  Header (160 bits = 20 bytes)
    magic         32 bits   "JHAC"
    version        8 bits
    sample rate   32 bits   Hz
    num samples   32 bits   length of the original signal
    num frames    32 bits
    target kbps   16 bits
    PAM model id   8 bits   0 = baseline, 1 = improved (same size for both)

  Each frame
    49 x 4 bits       allocation code = bits per coefficient (0, 2..15)
    6 bits per band   scalefactor index, only for bands with bits > 0
    values            for each band with b > 0: width x b bits.
                      A value q in [-L, L] is stored as q + L (0 .. 2^b - 2).

  End: zero bits up to the next whole byte.
"""

from dataclasses import dataclass

import numpy as np

from .bands import BAND_WIDTH, NUM_BANDS
from .constants import ALLOC_CODE_BITS, SF_INDEX_BITS

MAGIC = b"JHAC"
VERSION = 1

HEADER_FIELDS = [            # (name, bits)
    ("magic", 32),
    ("version", 8),
    ("sample_rate", 32),
    ("num_samples", 32),
    ("num_frames", 32),
    ("target_kbps", 16),
    ("model_id", 8),
]
HEADER_BITS = sum(bits for _, bits in HEADER_FIELDS)    # 160


class BitWriter:
    """Collect bits in memory, then give them back as bytes."""

    def __init__(self):
        self._chunks = []
        self.num_bits = 0

    def write(self, value, nbits):
        """Write one unsigned int with nbits bits."""
        self.write_array([value], nbits)

    def write_array(self, values, nbits):
        """Write many unsigned ints, each with nbits bits (vectorized)."""
        if nbits == 0:
            return
        if not 0 < nbits <= 63:
            raise ValueError("nbits must be 1 .. 63")
        v = np.asarray(values, dtype=np.int64).ravel()
        if v.size == 0:
            return
        if v.min() < 0 or v.max() >= (1 << nbits):
            raise ValueError(f"value does not fit in {nbits} bits")
        shifts = np.arange(nbits - 1, -1, -1, dtype=np.int64)
        bits = ((v[:, None] >> shifts) & 1).astype(np.uint8).ravel()
        self._chunks.append(bits)
        self.num_bits += bits.size

    def to_bytes(self):
        """All bits so far, with zero bits added up to a whole byte."""
        if not self._chunks:
            return b""
        return np.packbits(np.concatenate(self._chunks)).tobytes()  # pads with 0


class BitReader:
    """Read bits from a bytes object, in the same order BitWriter wrote them."""

    def __init__(self, data):
        self._bits = np.unpackbits(np.frombuffer(data, dtype=np.uint8))
        self.pos = 0

    @property
    def bits_left(self):
        return self._bits.size - self.pos

    def read(self, nbits):
        """Read one unsigned int with nbits bits."""
        return int(self.read_array(1, nbits)[0])

    def read_array(self, count, nbits):
        """Read `count` unsigned ints with nbits bits each. Returns int64 array."""
        if nbits == 0 or count == 0:
            return np.zeros(count, dtype=np.int64)
        need = count * nbits
        if need > self.bits_left:
            raise EOFError("not enough bits left in the file")
        chunk = self._bits[self.pos:self.pos + need].reshape(count, nbits).astype(np.int64)
        self.pos += need
        weights = np.int64(1) << np.arange(nbits - 1, -1, -1, dtype=np.int64)
        return (chunk * weights).sum(axis=1)


@dataclass
class Header:
    sample_rate: int
    num_samples: int
    num_frames: int
    target_kbps: int
    model_id: int
    version: int = VERSION


def write_header(writer, header):
    values = {
        "magic": int.from_bytes(MAGIC, "big"),
        "version": header.version,
        "sample_rate": header.sample_rate,
        "num_samples": header.num_samples,
        "num_frames": header.num_frames,
        "target_kbps": header.target_kbps,
        "model_id": header.model_id,
    }
    for name, nbits in HEADER_FIELDS:
        writer.write(values[name], nbits)


def read_header(reader):
    values = {name: reader.read(nbits) for name, nbits in HEADER_FIELDS}
    if values.pop("magic").to_bytes(4, "big") != MAGIC:
        raise ValueError("not a JHAC file (wrong magic)")
    if values["version"] != VERSION:
        raise ValueError(f"unknown version {values['version']}")
    return Header(**values)


def _half_levels(b):
    return (1 << (b - 1)) - 1          # L = 2^(b-1) - 1


def write_frame(writer, bits, sf_idx, q_bands):
    """Write one frame. bits, sf_idx: (49,). q_bands: 49 int arrays."""
    bits = np.asarray(bits, dtype=np.int64)
    writer.write_array(bits, ALLOC_CODE_BITS)
    active = bits > 0
    writer.write_array(np.asarray(sf_idx)[active], SF_INDEX_BITS)
    for b in np.flatnonzero(active):
        nb = int(bits[b])
        q = np.asarray(q_bands[b], dtype=np.int64)
        if q.size != BAND_WIDTH[b]:
            raise ValueError(f"band {b}: expected {BAND_WIDTH[b]} values, got {q.size}")
        writer.write_array(q + _half_levels(nb), nb)


def read_frame(reader):
    """Read one frame. Returns (bits (49,), sf_idx (49,), q_bands list)."""
    bits = reader.read_array(NUM_BANDS, ALLOC_CODE_BITS)
    if np.any(bits == 1):
        raise ValueError("allocation code 1 is not allowed")
    active = bits > 0
    sf_idx = np.zeros(NUM_BANDS, dtype=np.int64)
    sf_idx[active] = reader.read_array(int(active.sum()), SF_INDEX_BITS)
    q_bands = []
    for b in range(NUM_BANDS):
        nb = int(bits[b])
        if nb == 0:
            q_bands.append(np.zeros(0, dtype=np.int64))
        else:
            q_bands.append(reader.read_array(int(BAND_WIDTH[b]), nb) - _half_levels(nb))
    return bits, sf_idx, q_bands
