"""Synchronous image API; historical imports remain supported."""

from .client import ImageClient, ImageError, ImageResult, ImageSource, prepare_edit, validate_prompt
from .inspection import inspect_images
from .options import DEFAULT_MODEL, ImageOptions
from .streaming import ImagePreview

__all__ = [
    "DEFAULT_MODEL",
    "ImageClient",
    "ImageError",
    "ImageOptions",
    "ImageResult",
    "ImagePreview",
    "ImageSource",
    "prepare_edit",
    "inspect_images",
    "validate_prompt",
]
