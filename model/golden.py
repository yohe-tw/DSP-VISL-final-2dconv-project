"""Generate independent INT32 reference results and row-major Icarus fixtures."""

from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view


def checked_int8(data, shape):
    a = np.asarray(data)
    if a.shape != shape or not np.issubdtype(a.dtype, np.integer):
        raise ValueError(f"Expected an integer matrix of shape {shape}, got {a.shape} {a.dtype}")
    if a.min() < -128 or a.max() > 127:
        raise ValueError("All pixels and weights must be in [-128, 127]")
    return a.astype(np.int8)


def golden(image, kernel):
    """Valid cross-correlation. Cast before multiplying to avoid INT8 overflow."""
    image = checked_int8(image, (32, 32)).astype(np.int32)
    kernel = checked_int8(kernel, (3, 3)).astype(np.int32)
    windows = sliding_window_view(image, (3, 3))
    return np.sum(windows * kernel, axis=(-2, -1), dtype=np.int32)


def sample_cases():
    rng = np.random.default_rng(42)
    image = rng.integers(-128, 128, size=(32, 32), dtype=np.int8)
    kernel = rng.integers(-128, 128, size=(3, 3), dtype=np.int8)
    # A one-hot tap turns the whole reference into an easy-to-check slice.
    top_right = np.zeros((3, 3), dtype=np.int8)
    top_right[0, 2] = 1
    return {
        "random": (image, kernel),
        "asymmetric": (image, top_right),
        "zero": (np.zeros_like(image), kernel),
        "max": (np.full_like(image, -128), np.full_like(kernel, -128)),
        "min": (np.full_like(image, -128), np.full_like(kernel, 127)),
        "gaps": (image, kernel),
    }


def read_csv(path, shape):
    # Read as strings first so a fractional entry cannot be silently truncated.
    entries = np.loadtxt(path, delimiter=",", dtype=str)
    return checked_int8(entries.astype(np.int64), shape)


def write_case(folder: Path, image, kernel):
    expected = golden(image, kernel)
    folder.mkdir(parents=True, exist_ok=True)
    for name, values, width in (("image", image, 8), ("kernel", kernel, 8),
                                ("expected", expected, 32)):
        np.savetxt(folder / f"{name}.csv", values, fmt="%d", delimiter=",")
        mask = (1 << width) - 1
        with (folder / f"{name}.hex").open("w", encoding="ascii") as f:
            for n in values.flat:
                f.write(f"{int(n) & mask:0{width // 4}x}\n")
    return expected
