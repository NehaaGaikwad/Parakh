from __future__ import annotations

import io
import random

from PIL import Image


def make_image(width: int = 64, height: int = 48, *, seed: int = 1, fmt: str = "PNG", exif: bool = False) -> bytes:
    """A small noisy image (distinct seeds give distinct bytes)."""
    rng = random.Random(seed)
    image = Image.new("RGB", (width, height))
    image.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256)) for _ in range(width * height)])
    buffer = io.BytesIO()
    if exif:
        data = Image.Exif()
        data[0x010E] = "SECRET-DESCRIPTION-MARKER"  # ImageDescription
        data[0x0112] = 6  # orientation: rotate 90 clockwise
        image.save(buffer, format="JPEG", exif=data)
    else:
        image.save(buffer, format=fmt)
    return buffer.getvalue()


def upload(call, scan_id, actor, *, data: bytes | None = None, panel: str = "nutrition", name: str = "label.png", **kw):
    data = data if data is not None else make_image()
    return call("POST", f"/scans/{scan_id}/images", actor=actor, files={"image": (name, data, "image/png")}, data={"panel": panel}, **kw)
