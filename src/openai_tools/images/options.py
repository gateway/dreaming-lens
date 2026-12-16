"""Dated raster capabilities and deterministic local request resolution."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

DEFAULT_MODEL = "gpt-image-2.6-flare"
CAPABILITY_VERSION = "2026-12-01"
MODELS = (DEFAULT_MODEL, "gpt-image-2.6-sunburst")
# Application presets, not provider model names or implied service tiers.
PRESETS = {
    "draft": {"quality": "low", "complexity": "low", "resolution": "1k"},
    "standard": {"quality": "medium", "complexity": "high", "resolution": "1k"},
    "final": {"quality": "high", "complexity": "high", "resolution": "2k"},
}
RESOLUTIONS = {"1k": 1024, "2k": 2048, "4k": 3840}


def _aspect(value: str) -> Fraction:
    if not isinstance(value, str) or not re.fullmatch(r"[1-9]\d*:[1-9]\d*", value):
        raise ValueError("aspect must be positive WIDTH:HEIGHT integers")
    width, height = map(int, value.split(":"))
    ratio = Fraction(width, height)
    if not Fraction(1, 3) <= ratio <= 3:
        raise ValueError("aspect must be between 1:3 and 3:1")
    return ratio


def _long_edge(value: str | int) -> int:
    edge = RESOLUTIONS.get(value) if isinstance(value, str) else value
    if type(edge) is not int or not 1 <= edge <= 3840:
        raise ValueError("resolution must be 1k, 2k, 4k or a long edge from 1 to 3840")
    return edge


def _dimensions(size: str) -> tuple[int, int]:
    if not isinstance(size, str) or not re.fullmatch(r"[1-9]\d*x[1-9]\d*", size):
        raise ValueError("size must be auto or WIDTHxHEIGHT")
    width, height = map(int, size.split("x"))
    if width % 16 or height % 16 or max(width, height) > 3840:
        raise ValueError("dimensions must be multiples of 16 with neither edge above 3840")
    if not Fraction(1, 3) <= Fraction(width, height) <= 3:
        raise ValueError("dimensions must have an aspect between 1:3 and 3:1")
    if not 655_360 <= width * height <= 8_294_400:
        raise ValueError("dimensions must contain 655360 to 8294400 pixels")
    return width, height


def _resolve_size(size: str | None, aspect: str | None, resolution: str | int | None) -> str:
    ratio = _aspect(aspect) if aspect is not None else Fraction(1)
    if size is not None:
        if resolution is not None:
            raise ValueError("size and resolution cannot be combined")
        if size == "auto":
            if aspect is not None:
                raise ValueError("auto size cannot be combined with aspect")
            return size
        width, height = _dimensions(size)
        if aspect is not None and Fraction(width, height) != ratio:
            raise ValueError("size conflicts with aspect")
        return size
    edge = _long_edge(resolution if resolution is not None else "1k")
    return _ratio_size(ratio, edge)


def _ratio_size(ratio: Fraction, target: int) -> str:
    # Reduced ratio units times 16 enumerate every exact-ratio supported size.
    unit_width, unit_height = ratio.numerator * 16, ratio.denominator * 16
    exact = []
    for scale in range(1, 3840 // max(unit_width, unit_height) + 1):
        width, height = unit_width * scale, unit_height * scale
        if 655_360 <= width * height <= 8_294_400:
            exact.append((width, height))
    if exact:
        width, height = min(exact, key=lambda pair: (abs(max(pair) - target), max(pair)))
        return f"{width}x{height}"
    return _approximate_size(ratio, target)


def _approximate_size(ratio: Fraction, target: int) -> str:
    candidates = []
    for edge in range(16, 3841, 16):
        ideal_short = edge / ratio if ratio >= 1 else edge * ratio
        floor_short = 16 * (ideal_short // 16)
        # At each long edge, allow only the two neighboring short-edge multiples.
        # The aspect approximation therefore never moves the short edge by 16px.
        for short in (floor_short, floor_short + 16):
            width, height = (edge, short) if ratio >= 1 else (short, edge)
            try:
                _dimensions(f"{width}x{height}")
            except ValueError:
                continue
            candidates.append((width, height))
    if not candidates:
        raise ValueError("aspect has no supported approximate dimensions")
    width, height = min(
        candidates,
        key=lambda pair: (
            abs(max(pair) - target),
            abs(Fraction(*pair) - ratio),
            max(pair),
            pair,
        ),
    )
    return f"{width}x{height}"


@dataclass(frozen=True)
class ImageOptions:
    """Explicit fields override a named preset, then application defaults apply.

    The original six positional fields retain their order. ``size`` becomes the
    resolved API size; ``requested_dimensions`` retains the caller's size inputs.
    """

    model: str = DEFAULT_MODEL
    n: int = 1
    size: str | None = None
    quality: str | None = None
    output_format: str = "png"
    background: str = "auto"
    complexity: str | None = None
    output_compression: int | None = None
    aspect: str | None = None
    resolution: str | int | None = None
    preset: str | None = None
    partial_images: int | None = None
    frame_count: int | None = None
    frame_duration_ms: int | None = None
    svg_model: str | None = None
    requested_dimensions: dict[str, str | int | None] = field(init=False, compare=False)

    def __post_init__(self) -> None:
        if self.model not in MODELS:
            raise ValueError(
                "model has no validated capability profile; use a 2.6 Flare/Sunburst ID"
            )
        if type(self.n) is not int or not 1 <= self.n <= 10:
            raise ValueError("n must be an integer from 1 to 10")
        if self.preset is not None and self.preset not in PRESETS:
            raise ValueError("preset must be draft, standard or final")
        defaults = PRESETS[self.preset] if self.preset else {}
        object.__setattr__(
            self,
            "requested_dimensions",
            {
                "size": self.size,
                "aspect": self.aspect,
                "resolution": self.resolution,
            },
        )
        resolution = self.resolution
        if resolution is None and self.size is None:
            resolution = defaults.get("resolution")
        object.__setattr__(
            self,
            "size",
            self._gif_size()
            if self.output_format == "gif"
            else _resolve_size(self.size, self.aspect, resolution),
        )
        object.__setattr__(
            self,
            "quality",
            self.quality if self.quality is not None else defaults.get("quality", "medium"),
        )
        object.__setattr__(
            self,
            "complexity",
            (
                self.complexity
                if self.complexity is not None
                else defaults.get("complexity", "high")
            ),
        )
        if self.partial_images is not None:
            if type(self.partial_images) is not int or not 0 <= self.partial_images <= 3:
                raise ValueError("partial_images must be an integer from 0 to 3")
            if self.n != 1:
                raise ValueError("streaming requires n=1; multi-image event mapping is unverified")
        self._validate_controls()
        self._validate_animation()
        self._validate_svg()

    def _validate_controls(self) -> None:
        if self.quality not in ("auto", "low", "medium", "high", "xhigh", "max"):
            raise ValueError("unsupported quality")
        if self.complexity not in ("low", "medium", "high"):
            raise ValueError("complexity must be low, medium or high")
        if self.output_format not in ("png", "jpeg", "webp", "svg", "gif"):
            raise ValueError("output_format must be png, jpeg, webp, svg or gif")
        if self.background not in ("auto", "opaque", "transparent"):
            raise ValueError("unsupported background")
        if self.background == "transparent" and self.output_format not in ("png", "webp"):
            raise ValueError("transparent backgrounds require png or webp")
        if self.output_compression is not None:
            if type(self.output_compression) is not int or not 0 <= self.output_compression <= 100:
                raise ValueError("output_compression must be an integer from 0 to 100")
            if self.output_format not in ("jpeg", "webp"):
                raise ValueError("output_compression requires jpeg or webp")

    def _validate_svg(self) -> None:
        if self.svg_model is not None:
            if self.output_format != "svg":
                raise ValueError("svg_model requires SVG output")
            if not isinstance(self.svg_model, str) or not self.svg_model.strip():
                raise ValueError("svg_model must be a nonempty model ID")
        if self.output_format == "svg" and (self.n != 1 or self.partial_images is not None):
            raise ValueError("SVG requires n=1 and does not support streaming/partial_images")

    def _gif_size(self) -> str:
        # Numeric GIF model budgets are unpublished; do not reuse still-image limits.
        if self.size not in (None, "auto") or any(
            value is not None for value in (self.aspect, self.resolution, self.preset)
        ):
            raise ValueError("GIF requires auto size; explicit GIF pixel budgets are unverified")
        return "auto"

    def validate_edit(self, *, mask: bool, markup: bool) -> None:
        if self.output_format == "svg":
            raise ValueError("SVG output is supported only for generation")
        if self.output_format == "gif" and (mask or markup):
            raise ValueError("GIF edits do not support mask or markup")

    def _validate_animation(self) -> None:
        if self.output_format != "gif":
            if self.frame_count is not None or self.frame_duration_ms is not None:
                raise ValueError("frame controls require GIF output")
            return
        if self.n != 1 or self.partial_images is not None:
            raise ValueError("GIF requires n=1 and does not support streaming/partial_images")
        count = self.frame_count if self.frame_count is not None else 9
        duration = self.frame_duration_ms if self.frame_duration_ms is not None else 200
        if type(count) is not int or not 2 <= count <= 16:
            raise ValueError("frame_count must be an integer from 2 to 16")
        if type(duration) is not int or not 20 <= duration <= 2000 or duration % 10:
            raise ValueError("frame_duration_ms must be 20 to 2000 in exact 10 ms steps")
        object.__setattr__(self, "frame_count", count)
        object.__setattr__(self, "frame_duration_ms", duration)

    def request_parameters(self) -> dict[str, Any]:
        """Only provider parameters; local presets and dimension inputs stay local."""
        parameters = {
            name: getattr(self, name)
            for name in (
                "model",
                "n",
                "size",
                "quality",
                "output_format",
                "background",
                "complexity",
            )
        }
        if self.output_compression is not None:
            parameters["output_compression"] = self.output_compression
        if self.svg_model is not None:
            parameters["svg"] = {"model": self.svg_model}
        if self.partial_images is not None:
            parameters.update(stream=True, partial_images=self.partial_images)
        if self.output_format == "gif":
            parameters.update(
                frame_count=self.frame_count, frame_duration_ms=self.frame_duration_ms
            )
        return parameters
