"""Raster upload validation; preserve encoded bytes and caller reference order."""

from __future__ import annotations

import io
from collections.abc import Sequence
from pathlib import Path

from PIL import Image, UnidentifiedImageError

ImageSource = str | Path | bytes


def inspect_image(
    data: bytes, *, max_pixels: int | None = None
) -> tuple[str, tuple[int, int], bool]:
    try:
        with Image.open(io.BytesIO(data)) as image:
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("raster edits and outputs require single-frame images")
            fmt, size = image.format, image.size
            if max_pixels is not None and size[0] * size[1] > max_pixels:
                raise ValueError(f"image must contain at most {max_pixels:,} pixels")
            alpha = "A" in image.getbands() or "transparency" in image.info
            image.verify()
        if fmt not in ("PNG", "JPEG", "WEBP"):
            raise ValueError("image must be PNG, JPEG or WebP")
        # verify() checks structure; JPEG truncation can surface only on full decode.
        with Image.open(io.BytesIO(data)) as image:
            image.load()
        return fmt.lower(), size, alpha
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValueError("invalid or oversized image") from None


def _load(
    source: ImageSource,
    *,
    mask: bool = False,
    limit: int = 50 * 1024 * 1024,
    max_pixels: int | None = None,
) -> tuple[bytes, str, tuple[int, int]]:
    if mask:
        limit = 4 * 1024 * 1024
    if isinstance(source, bytes):
        data = source
    elif isinstance(source, (str, Path)):
        with Path(source).open("rb") as file:
            data = file.read(limit)
    else:
        raise ValueError("image inputs must be paths or encoded bytes")
    if not data or len(data) >= limit:
        raise ValueError("mask must be under 4 MB" if mask else "image must be under 50 MB")
    fmt, dimensions, alpha = inspect_image(data, max_pixels=max_pixels)
    if mask and (fmt != "png" or not alpha):
        raise ValueError("mask must be a PNG with an alpha channel")
    return data, fmt, dimensions


def prepare_edit(
    images: Sequence[ImageSource],
    mask: ImageSource | None = None,
    *,
    markup: ImageSource | None = None,
) -> tuple[list[tuple[str, bytes, str]], tuple[str, bytes, str] | None]:
    """Validate encoded references and construct SDK uploads without changing pixels."""
    if mask is not None and markup is not None:
        raise ValueError("mask and markup cannot be combined")
    if isinstance(images, (str, bytes, Path)) or not 1 <= len(images) <= 16:
        raise ValueError("images must be a sequence of 1 to 16 paths or encoded images")
    uploads = []
    first_size = None
    for index, source in enumerate(images):
        data, fmt, dimensions = _load(source)
        if index == 0:
            first_size = dimensions
        uploads.append((f"reference-{index + 1}.{fmt}", data, f"image/{fmt}"))
    mask_upload = None
    if mask is not None:
        data, _, dimensions = _load(mask, mask=True)
        if dimensions != first_size:
            raise ValueError("mask dimensions must match the first reference image")
        mask_upload = ("mask.png", data, "image/png")
    if markup is not None:
        mask_upload = _markup(markup, uploads[0][1])
    return uploads, mask_upload


def _markup(source: ImageSource, first: bytes) -> tuple[str, bytes, str]:
    data, fmt, _ = _load(source, limit=50_000_000)
    if fmt != "png":
        raise ValueError("markup must be a transparent PNG")
    with Image.open(io.BytesIO(first)) as image:
        size = _oriented_size(image)
    with Image.open(io.BytesIO(data)) as image:
        if _oriented_size(image) != size:
            raise ValueError("markup dimensions must match the first reference after orientation")
        if size[0] * size[1] > 16_777_216:
            raise ValueError("markup and first image must each contain at most 16,777,216 pixels")
        if image.convert("RGBA").getchannel("A").getextrema()[0] == 255:
            raise ValueError("markup PNG must contain transparent pixels")
    return "markup.png", data, "image/png"


def _oriented_size(image: Image.Image) -> tuple[int, int]:
    width, height = image.size
    return (height, width) if image.getexif().get(274) in (5, 6, 7, 8) else (width, height)
