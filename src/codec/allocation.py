"""Greedy bit allocation and a simple bit reservoir.

For each band we know:
  - E: the MDCT energy of the band (sum of X[k]^2),
  - SMR: from the PAM (a ratio, in dB),
  - allowed noise = E / SMR (as power ratio),
  - predicted quantization noise with b bits:
        b = 0:  noise = E (the whole band is set to zero)
        b >= 2: noise = min(step^2 / 12 * width, E)
    The min() is there because a midtread quantizer never makes more
    noise than setting the band to zero (each error is at most |x|).
  - NMR = noise / allowed noise. NMR < 0 dB means the noise is masked.

Greedy loop: give bits to the band with the highest NMR. The cost of a
step is width * (new bits - old bits); the first step (0 -> 2 bits) also
pays 6 bits for the scalefactor. We stop when no step fits in the budget.
When all NMR are already below 0 dB we do NOT stop: the spare bits keep
lowering the NMR. Bits that are not used go to the bit reservoir and the
next frame can use them.

This module is used only by the encoder. The decoder must not import it.
"""

from dataclasses import dataclass

import numpy as np

from .bands import BAND_WIDTH, NUM_BANDS, band_sum
from .constants import ALLOC_CODE_BITS, FS, SF_INDEX_BITS
from .quantize import MAX_BITS, SF_TABLE, band_scalefactors, step_size

# Every frame always sends one allocation code per band.
FIXED_FRAME_BITS = NUM_BANDS * ALLOC_CODE_BITS      # 196 bits


def frame_bits(bits):
    """Total bits of one frame with this allocation (side info + values)."""
    bits = np.asarray(bits)
    active = bits > 0
    return int(FIXED_FRAME_BITS + np.sum(SF_INDEX_BITS + bits[active] * BAND_WIDTH[active]))


@dataclass
class Allocation:
    """Result for one frame.

    bits:      (49,) bits per coefficient in each band (0, 2..15)
    sf_idx:    (49,) scalefactor index (0 for bands with 0 bits)
    used_bits: total bits of the frame, same as frame_bits(bits)
    nmr_db:    (49,) predicted NMR after allocation (-inf for empty bands)
    """
    bits: np.ndarray
    sf_idx: np.ndarray
    used_bits: int
    nmr_db: np.ndarray


def predicted_noise(energy, sf, bits, width):
    """Predicted quantization noise power of each band (see module doc)."""
    bits = np.asarray(bits)
    q_noise = step_size(sf, np.maximum(bits, 2)) ** 2 / 12.0 * width
    return np.where(bits == 0, energy, np.minimum(q_noise, energy))


def allocate(coeffs, smr_db, budget_bits):
    """Greedy allocation for one frame.

    Input: coeffs (1024,) MDCT values, smr_db (49,) from the PAM,
    budget_bits = all bits this frame may use (side info included).
    Output: Allocation.
    """
    coeffs = np.asarray(coeffs, dtype=np.float64)
    energy = band_sum(coeffs ** 2)
    sf_idx = band_scalefactors(coeffs)
    sf = SF_TABLE[sf_idx]
    allowed = energy / 10.0 ** (np.asarray(smr_db, dtype=np.float64) / 10.0)

    active = energy > 0          # an all-zero band needs no bits
    bits = np.zeros(NUM_BANDS, dtype=np.int64)
    noise = energy.copy()
    nmr = np.zeros(NUM_BANDS)
    nmr[active] = noise[active] / allowed[active]
    remaining = budget_bits - FIXED_FRAME_BITS

    while True:
        next_bits = np.where(bits == 0, 2, bits + 1)
        cost = BAND_WIDTH * (next_bits - bits) + np.where(bits == 0, SF_INDEX_BITS, 0)
        can_grow = active & (bits < MAX_BITS) & (cost <= remaining)
        if not can_grow.any():
            break
        j = int(np.argmax(np.where(can_grow, nmr, -np.inf)))
        remaining -= cost[j]
        bits[j] = next_bits[j]
        noise[j] = predicted_noise(energy[j], sf[j], bits[j], BAND_WIDTH[j])
        nmr[j] = noise[j] / allowed[j]

    with np.errstate(divide="ignore"):
        nmr_db = np.where(active, 10.0 * np.log10(np.maximum(nmr, 1e-300)), -np.inf)
    return Allocation(
        bits=bits,
        sf_idx=np.where(bits > 0, sf_idx, 0),
        used_bits=frame_bits(bits),
        nmr_db=nmr_db,
    )


class BitReservoir:
    """Spread the bit budget over the frames and carry unused bits forward.

    per-frame budget = (target rate * duration - header bits) / frames.
    Frame t may use per_frame + (bits not used by earlier frames).
    So the total never goes over the target (except < 8 bits of byte
    padding at the end), and unused bits are not lost.

    Silent frames (all MDCT values are exactly 0) can only use the 196 bits
    of allocation codes. If they kept a normal share, the bits would be
    lost when the silence is at the end of the file. So silent frames get
    exactly 196 bits, and the rest is shared by the frames with sound:
        per_frame = (target * duration - header - silent * 196) / sound_frames
    With no silent frames this is the same as the simple formula above.
    """

    def __init__(self, target_kbps, num_samples, silent, header_bits):
        """silent: bool array, one value per frame (True = all-zero frame)."""
        self.silent = np.asarray(silent, dtype=bool)
        duration = num_samples / FS
        total = (target_kbps * 1000.0 * duration - header_bits
                 - self.silent.sum() * FIXED_FRAME_BITS)
        self.per_frame = total / max(1, int((~self.silent).sum()))
        if self.per_frame < FIXED_FRAME_BITS + SF_INDEX_BITS + 2 * BAND_WIDTH.min():
            raise ValueError(f"{target_kbps} kb/s is too low: {self.per_frame:.0f} bits per frame")
        self.balance = 0.0

    def budget(self, t):
        """Bits frame t may use."""
        if self.silent[t]:
            return FIXED_FRAME_BITS
        return int(np.floor(self.per_frame + self.balance))

    def spend(self, t, used_bits):
        """Tell the reservoir how many bits frame t really used."""
        if not self.silent[t]:
            self.balance += self.per_frame - used_bits
