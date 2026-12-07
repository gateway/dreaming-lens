"""Compatibility imports; image configuration belongs to :mod:`openai_tools.images`."""

from .images.options import (
    CAPABILITY_VERSION,
    DEFAULT_MODEL,
    MODELS,
    PRESETS,
    RESOLUTIONS,
    ImageOptions,
)

__all__ = [
    "CAPABILITY_VERSION",
    "DEFAULT_MODEL",
    "MODELS",
    "PRESETS",
    "RESOLUTIONS",
    "ImageOptions",
]
