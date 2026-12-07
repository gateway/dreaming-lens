"""Bounded static SVG validation. Never render, resolve entities or fetch resources."""

from __future__ import annotations

import math
import re
from typing import Any, NoReturn
from xml.parsers import expat

_NAMESPACE = "http://www.w3.org/2000/svg}"
_ELEMENTS = frozenset(
    [
        "svg",
        "g",
        "defs",
        "path",
        "rect",
        "circle",
        "ellipse",
        "line",
        "polyline",
        "polygon",
        "text",
        "tspan",
        "title",
        "desc",
        "linearGradient",
        "radialGradient",
        "stop",
        "clipPath",
        "mask",
    ]
)
_PRESENTATION = frozenset(
    [
        "fill",
        "fill-opacity",
        "fill-rule",
        "stroke",
        "stroke-width",
        "stroke-opacity",
        "stroke-linecap",
        "stroke-linejoin",
        "stroke-miterlimit",
        "stroke-dasharray",
        "stroke-dashoffset",
        "opacity",
        "clip-path",
        "clip-rule",
        "mask",
        "color",
        "font-family",
        "font-size",
        "font-style",
        "font-weight",
        "text-anchor",
        "dominant-baseline",
        "letter-spacing",
        "word-spacing",
        "stop-color",
        "stop-opacity",
        "visibility",
        "display",
        "paint-order",
        "vector-effect",
    ]
)
_ATTRIBUTES = _PRESENTATION | frozenset(
    [
        "id",
        "x",
        "y",
        "x1",
        "y1",
        "x2",
        "y2",
        "cx",
        "cy",
        "r",
        "rx",
        "ry",
        "width",
        "height",
        "viewBox",
        "preserveAspectRatio",
        "d",
        "points",
        "transform",
        "gradientUnits",
        "gradientTransform",
        "offset",
        "spreadMethod",
        "fx",
        "fy",
        "fr",
        "clipPathUnits",
        "maskUnits",
        "maskContentUnits",
        "dx",
        "dy",
        "rotate",
        "textLength",
        "lengthAdjust",
        "version",
    ]
)


def _reject(*args: Any) -> NoReturn:
    raise ValueError("unsupported SVG XML construct")


def _value(value: str) -> None:
    # No CSS escapes, entities after XML decoding, external URLs or declaration syntax.
    if any(char in value for char in "\\&@<>\"'{};"):
        raise ValueError("unsupported SVG attribute value")
    remainder = re.sub(r"url\(#[A-Za-z_][\w.-]*\)", "", value)
    functions = re.findall(r"([A-Za-z][\w-]*)\s*\(", remainder)
    allowed = {
        "rgb",
        "rgba",
        "hsl",
        "hsla",
        "matrix",
        "translate",
        "rotate",
        "scale",
        "skewX",
        "skewY",
    }
    if set(functions) - allowed or re.search(r"url|:|/\*", remainder, re.IGNORECASE):
        raise ValueError("external or unsupported SVG resource")


def _attribute(name: str, value: str) -> None:
    if name == "style":
        for declaration in value.split(";"):
            if not declaration.strip():
                continue
            key, separator, content = declaration.partition(":")
            if not separator or key.strip() not in _PRESENTATION:
                raise ValueError("unsupported SVG style")
            _value(content)
    elif name in _ATTRIBUTES:
        _value(value)
    else:
        raise ValueError("unsupported SVG attribute")


def _dimension(value: str) -> int:
    if not re.fullmatch(r"\d+(?:\.0+)?(?:px)?", value):
        raise ValueError("SVG viewport requires integer pixel dimensions")
    number = float(value.removesuffix("px"))
    if not math.isfinite(number) or not 0 < number <= 16384:
        raise ValueError("unsupported SVG viewport")
    return int(number)


def _declaration(version: str, encoding: str | None, standalone: int) -> None:
    if encoding is not None and encoding.lower() not in ("utf-8", "utf8"):
        _reject()


def inspect_svg(data: bytes) -> tuple[int, int]:
    """Accept a conservative static-vector subset; retain the original bytes untouched.

    Canvas dimensions describe the SVG viewport, not the generated reference raster.
    No optional renderer is installed or invoked by this library.
    """
    if len(data) > 10_000_000:
        raise ValueError("SVG exceeds local 10 MB bound")
    text = data.decode("utf-8")
    parser = expat.ParserCreate(namespace_separator="}")
    depth = count = 0
    viewport: dict[str, str] = {}

    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal depth, count
        depth += 1
        count += 1
        if depth > 128 or count > 100_000 or name.removeprefix(_NAMESPACE) not in _ELEMENTS:
            raise ValueError("unsupported SVG structure")
        if count == 1:
            if name != _NAMESPACE + "svg":
                raise ValueError("SVG root must use the SVG namespace")
            viewport.update(attributes)
        for key, value in attributes.items():
            _attribute(key, value)

    def end(name: str) -> None:
        nonlocal depth
        depth -= 1

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.XmlDeclHandler = _declaration
    parser.StartDoctypeDeclHandler = _reject
    parser.EntityDeclHandler = _reject
    parser.ExternalEntityRefHandler = _reject
    parser.ProcessingInstructionHandler = _reject
    try:
        parser.Parse(text, True)
    except expat.ExpatError:
        raise ValueError("invalid SVG XML") from None
    return _viewport_dimensions(viewport)


def _viewport_dimensions(viewport: dict[str, str]) -> tuple[int, int]:
    if "width" in viewport and "height" in viewport:
        return _dimension(viewport["width"]), _dimension(viewport["height"])
    viewbox = re.split(r"[\s,]+", viewport.get("viewBox", "").strip())
    if len(viewbox) != 4 or not all(re.fullmatch(r"-?\d+(?:\.\d+)?", v) for v in viewbox):
        raise ValueError("SVG requires a viewport or viewBox")
    return _dimension(viewbox[2]), _dimension(viewbox[3])
