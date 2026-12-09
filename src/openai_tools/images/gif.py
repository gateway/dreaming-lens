"""Bounded GIF decoding without re-encoding or flattening the original animation."""

from __future__ import annotations

import io
import struct
from typing import Any

from PIL import Image, UnidentifiedImageError

from .options import ImageOptions

# Application decoding safeguards, not undocumented provider/model pixel budgets.
MAX_FRAME_PIXELS = 8_294_400
MAX_TOTAL_PIXELS = 64_000_000
MAX_ENCODED_BYTES = 50 * 1024 * 1024


def inspect_gif(data: bytes, options: ImageOptions) -> tuple[tuple[int, int], dict[str, Any]]:
    if len(data) > MAX_ENCODED_BYTES:
        raise ValueError("GIF exceeds local byte limit")
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "GIF":
                raise ValueError("expected GIF output")
            size = image.size
            pixels = size[0] * size[1]
            if pixels > MAX_FRAME_PIXELS:
                raise ValueError("GIF exceeds local per-frame pixel limit")
            loop = image.info.get("loop")
            durations = []
            dimensions = []
            for index in range(17):
                try:
                    image.seek(index)
                except EOFError:
                    break
                if index == 16 or pixels * (index + 1) > MAX_TOTAL_PIXELS:
                    raise ValueError("GIF exceeds local frame/total pixel limit")
                if image.size != size:
                    raise ValueError("GIF frame dimensions changed")
                image.load()  # Decode every frame, including later compressed frame data.
                durations.append(image.info.get("duration"))
                dimensions.append(list(image.size))
            if len(durations) != options.frame_count or any(
                delay != options.frame_duration_ms for delay in durations
            ):
                raise ValueError("GIF frame count or timing differs from requested controls")
            return size, {
                "frame_count": len(durations),
                "frame_durations_ms": durations,
                "duration_ms": sum(durations),
                "loop": loop,
                "frame_dimensions": dimensions,
            }
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        IndexError,
        struct.error,
        Image.DecompressionBombError,
    ):
        raise ValueError("invalid or oversized GIF") from None
