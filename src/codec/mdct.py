"""MDCT and inverse MDCT with a sine window.

MDCT means "modified discrete cosine transform".
It turns 2048 time samples into 1024 frequency numbers (coefficients).
Frames overlap by 50 %, so each sample is in two frames.

The inverse MDCT gives back a signal with "time aliasing" (a mirrored copy).
When we add the overlapping frames, the aliasing from one frame cancels
the aliasing from the next frame. This is called TDAC
(time domain aliasing cancellation).

TDAC works because the sine window follows the Princen-Bradley rule:
    w[n]^2 + w[n + M]^2 = 1   for n = 0 .. M-1
We use the same window for analysis and for synthesis.

Formulas (N = 2048, M = 1024, n0 = 0.5 + M/2):
    X[k] = sum_n  w[n] x[n] cos(pi/M (n + n0)(k + 0.5))        k = 0 .. M-1
    y[n] = w[n] (2/M) sum_k X[k] cos(pi/M (n + n0)(k + 0.5))   n = 0 .. N-1
"""

import numpy as np

from .constants import FRAME_LEN, HOP, NUM_COEFFS

N = FRAME_LEN
M = NUM_COEFFS
N0 = 0.5 + M / 2

_n = np.arange(N)
_k = np.arange(M)

# Sine window, used for analysis and synthesis.
WINDOW = np.sin(np.pi * (_n + 0.5) / N)

# Twiddle factors for the fast (FFT) version. See the docstrings below.
_PRE = np.exp(-1j * np.pi * _n / N)                  # before the FFT
_POST = np.exp(-1j * np.pi * N0 * (_k + 0.5) / M)    # after the FFT
_IPRE = np.exp(1j * np.pi * N0 * _k / M)             # before the inverse FFT
_IPOST = np.exp(1j * np.pi * (_n + N0) / N)          # after the inverse FFT


# ---- Padding and framing ---------------------------------------------------

def num_frames(length):
    """Number of MDCT frames for a signal with `length` samples.

    We add HOP zeros at the start. At the end we add zeros up to a
    multiple of HOP, then HOP more zeros. So every real sample is
    inside two frames, and TDAC can rebuild it.
    """
    blocks = -(-length // HOP)  # ceil(length / HOP)
    return blocks + 1


def pad_signal(x):
    """Add zeros at the start and at the end (see num_frames).

    Input: 1-D array, shape (L,).
    Output: 1-D array, shape ((num_frames(L) + 1) * HOP,).
    """
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 1:
        raise ValueError("pad_signal needs a 1-D (mono) signal")
    frames = num_frames(len(x))
    padded = np.zeros((frames + 1) * HOP)
    padded[HOP:HOP + len(x)] = x
    return padded


def frame_signal(x):
    """Cut the padded signal into overlapping frames.

    Input: 1-D array, shape (L,).
    Output: array, shape (num_frames(L), N). Frame t starts at
    padded sample t * HOP. The PAM uses these same frames.
    """
    padded = pad_signal(x)
    view = np.lib.stride_tricks.sliding_window_view(padded, N)[::HOP]
    return view.copy()


# ---- Fast MDCT (FFT) -------------------------------------------------------

def mdct_frames(frames):
    """Fast MDCT of many frames with one FFT of length N each.

    We write the cosine as the real part of a complex exponential:
        pi/M (n + n0)(k + 0.5) = 2 pi n k / N + pi n / N + pi n0 (k + 0.5) / M
    The first part is a normal FFT. The other two parts are
    simple multiplications (twiddle factors).

    Input: array, shape (F, N), time samples (not windowed yet).
    Output: array, shape (F, M), MDCT coefficients.
    """
    z = np.asarray(frames, dtype=np.float64) * WINDOW
    spec = np.fft.fft(z * _PRE, axis=-1)[..., :M]
    return np.real(spec * _POST)


def imdct_frames(coeffs):
    """Fast inverse MDCT of many frames. Output is already windowed.

    Input: array, shape (F, M).
    Output: array, shape (F, N). Add these frames with hop HOP
    to get the signal back.
    """
    coeffs = np.atleast_2d(np.asarray(coeffs, dtype=np.float64))
    full = np.zeros((coeffs.shape[0], N), dtype=np.complex128)
    full[:, :M] = coeffs * _IPRE
    y = (2.0 / M) * np.real(_IPOST * N * np.fft.ifft(full, axis=-1))
    return y * WINDOW


# ---- Main functions --------------------------------------------------------

def mdct_analysis(x):
    """Signal -> MDCT coefficients.

    Input: 1-D array, shape (L,), float samples.
    Output: array, shape (num_frames(L), M).
    """
    return mdct_frames(frame_signal(x))


def mdct_synthesis(coeffs, original_length):
    """MDCT coefficients -> signal, with overlap-add (TDAC).

    Input: array, shape (F, M), and the length L of the original signal.
    Output: 1-D array, shape (L,). The padding zeros are cut off,
    so the output lines up with the input sample by sample.
    """
    coeffs = np.atleast_2d(np.asarray(coeffs, dtype=np.float64))
    frames = coeffs.shape[0]
    if frames != num_frames(original_length):
        raise ValueError(
            f"got {frames} frames, but a signal of {original_length} samples "
            f"needs {num_frames(original_length)} frames")
    y = imdct_frames(coeffs)
    out = np.zeros((frames + 1) * HOP)
    # Frame t covers out[t*HOP : t*HOP + N]. Add the first and second halves.
    out[:frames * HOP] += y[:, :M].reshape(-1)
    out[HOP:(frames + 1) * HOP] += y[:, M:].reshape(-1)
    return out[HOP:HOP + original_length]


# ---- Slow direct formulas (only for tests) ---------------------------------

def _cos_matrix():
    """Cosine matrix C[k, n] = cos(pi/M (n + n0)(k + 0.5)), shape (M, N)."""
    return np.cos(np.pi / M * (_n[None, :] + N0) * (_k[:, None] + 0.5))


def mdct_direct(frames):
    """Slow MDCT, straight from the formula. Same input/output as mdct_frames."""
    frames = np.atleast_2d(np.asarray(frames, dtype=np.float64))
    return (frames * WINDOW) @ _cos_matrix().T


def imdct_direct(coeffs):
    """Slow inverse MDCT, straight from the formula. Same as imdct_frames."""
    coeffs = np.atleast_2d(np.asarray(coeffs, dtype=np.float64))
    return (2.0 / M) * (coeffs @ _cos_matrix()) * WINDOW
