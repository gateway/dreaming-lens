"""Bounded partial raster decoding for the direct Image API event contract."""

from __future__ import annotations

import base64
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .inputs import inspect_image
from .options import ImageOptions


@dataclass(frozen=True)
class ImagePreview:
    data: bytes
    index: int
    output_format: str
    incomplete: bool = True
    request_id: str | None = None


class ImageStream:
    """Keep received usage even when final image validation or persistence fails."""

    def __init__(self, operation: str, options: ImageOptions) -> None:
        self.prefix = "image_generation" if operation == "generate" else "image_edit"
        self.options = options
        self.received = 0
        self.usage: dict[str, Any] | None = None
        self.request_id: str | None = None

    def read(self, raw: Any, on_preview: Callable[[ImagePreview], None] | None) -> Any:
        self.request_id = raw.headers.get("x-request-id")
        with raw.parse() as stream:
            for event in stream:
                body = event.model_dump(exclude_unset=True)
                kind = body.get("type")
                if kind == f"{self.prefix}.completed":
                    usage = body.get("usage")
                    self.usage = usage
                    if usage is not None and not isinstance(usage, dict):
                        self.usage = {"unparsed_usage": usage}
                    if body.get("output_format") != self.options.output_format:
                        raise ValueError("unexpected final event format")
                    return body
                if kind != f"{self.prefix}.partial_image":
                    raise ValueError("unexpected image stream event")
                preview = self._preview(body)
                if on_preview is not None:
                    on_preview(preview)
        raise ValueError("image stream ended without a final event")

    def _preview(self, body: dict[str, Any]) -> ImagePreview:
        index = body.get("partial_image_index")
        limit = self.options.partial_images
        if type(index) is not int or index != self.received or limit is None or index >= limit:
            raise ValueError("invalid or excess partial image index")
        data = base64.b64decode(body["b64_json"], validate=True)
        fmt, _, _ = inspect_image(data)
        if fmt != self.options.output_format or body.get("output_format") != fmt:
            raise ValueError("unexpected preview format")
        self.received += 1
        return ImagePreview(data, index, fmt, request_id=self.request_id)

    def accounting_usage(self) -> dict[str, Any] | None:
        if self.usage is None:
            return None
        if not self.options.partial_images:
            return self.usage
        # Preserve raw counts. Do not add a surcharge that might already be included.
        return {
            **self.usage,
            "streaming_preview_cost": {
                "requested": self.options.partial_images,
                "received": self.received,
                "additional_image_tokens_per_preview": 100,
                "observed_additional_image_tokens": 100 * self.received,
                "included_in_reported_usage": "unknown",
            },
        }
