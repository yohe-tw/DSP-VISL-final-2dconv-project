"""Translate between ordinary grayscale files and the signed INT8 core."""

import json
from pathlib import Path

import numpy as np
from PIL import Image


# All built-in kernels are centrosymmetric. Flipping matters for custom kernels.
FILTERS = {
    "edge": [[0, -1, 0], [-1, 4, -1], [0, -1, 0]],
    "sharpen": [[0, -1, 0], [-1, 5, -1], [0, -1, 0]],
    "blur": [[1, 2, 1], [2, 4, 2], [1, 2, 1]],
    "identity": [[0, 0, 0], [0, 1, 0], [0, 0, 0]],
}


def load_pixels(path):
    """Subtract the zero point in a wider type, then pack as INT8."""
    with Image.open(path) as source:
        if source.size != (32, 32):
            raise ValueError(f"Expected a 32x32 image, got {source.width}x{source.height}")
        if source.mode not in ("L", "RGB", "RGBA", "P", "1", "LA"):
            raise ValueError("Use an 8-bit grayscale or RGB image")
        gray = np.asarray(source.convert("L"), dtype=np.int16)
    return (gray - 128).astype(np.int8)


def save_result(folder, image, kernel, actual, preset, operation, output=None):
    """Use the verified RTL samples for both the raw response and the preview."""
    pixels = image.astype(np.int32) + 128
    # sum((X - 128) * K) + 128 * sum(K) == sum(X * K)
    offset = 128 * int(kernel.sum())
    response = actual + offset
    np.savetxt(folder / "grayscale.csv", response, fmt="%d", delimiter=",")

    if preset == "edge":
        display = np.abs(response)
    elif preset == "blur":
        display = (response + 8) // 16  # nearest integer, half up
    else:
        display = response
    preview = display.clip(0, 255).astype(np.uint8)
    result = Image.fromarray(preview)
    result.save(folder / "output.png")
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        result.save(output)
    print("PNG:", output or folder / "output.png")

    # Include only numeric data and named modes, so the page works offline.
    data = dict(pixels=pixels.tolist(), kernel=kernel.tolist(), actual=actual.tolist(),
                preview=preview.tolist(), offset=offset, preset=preset, operation=operation)
    template = Path(__file__).with_name("inspect.html.in").read_text(encoding="utf-8")
    page = template.replace("__FRAME_DATA__", json.dumps(data, separators=(",", ":")))
    (folder / "inspect.html").write_text(page, encoding="utf-8")
    print("Inspect:", folder / "inspect.html")
