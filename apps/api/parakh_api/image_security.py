"""Validate uploaded label images before an OCR worker sees them."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_IMAGE_DIMENSION = 8_000
MAX_IMAGE_PIXELS = 32_000_000
FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


class ImageValidationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ValidatedImage:
    content: bytes
    extension: str
    width: int | None = None
    height: int | None = None


def validate_image(content: bytes, *, max_side: int = 0) -> ValidatedImage:
    if not content or len(content) > MAX_IMAGE_BYTES:
        raise ImageValidationError("The image must be between 1 byte and 12 MB.")
    try:
        with Image.open(io.BytesIO(content)) as source:
            source.verify()
        with Image.open(io.BytesIO(content)) as source:
            if source.format not in FORMATS:
                raise ImageValidationError("Upload a JPEG, PNG, or WebP label image.")
            width, height = source.size
            if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION or width * height > MAX_IMAGE_PIXELS:
                raise ImageValidationError("The image dimensions are too large for label extraction.")
            if max_side:
                source.draft("RGB", (max_side, max_side))  # decodes a large JPEG at reduced size, saving memory
            normalized = ImageOps.exif_transpose(source).convert("RGB")
            if max_side:
                normalized.thumbnail((max_side, max_side))
            target = io.BytesIO()
            normalized.save(target, format="JPEG", quality=95, optimize=True)
            return ValidatedImage(target.getvalue(), ".jpg", normalized.width, normalized.height)
    except Image.DecompressionBombError as exc:
        raise ImageValidationError("The image contains too many pixels for safe processing.") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageValidationError("The uploaded file is not a valid image.") from exc
