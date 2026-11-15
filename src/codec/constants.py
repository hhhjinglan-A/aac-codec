"""Fixed numbers for the whole codec. Every module reads them from here."""

FS = 48000              # sample rate in Hz
FRAME_LEN = 2048        # MDCT window length N (samples)
NUM_COEFFS = 1024       # MDCT coefficients per frame M = N / 2
HOP = 1024              # hop size between frames (samples)

PCM_BITS = 16                               # bits per sample in the WAV files
REFERENCE_KBPS = FS * PCM_BITS / 1000       # 768 kb/s, no compression

ALLOC_CODE_BITS = 4     # bits for the allocation code of one band
SF_INDEX_BITS = 6       # bits for the scalefactor index of one band
