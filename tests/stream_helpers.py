"""Controlled direct Image API SSE fixtures."""

import base64
import json

import httpx2 as httpx
from image_helpers import picture


def event(kind, **extra):
    return {
        "type": f"image_generation.{kind}",
        "b64_json": base64.b64encode(picture()).decode(),
        "created_at": 1,
        "background": "opaque",
        "size": "1024x1024",
        "quality": "medium",
        "output_format": "png",
        **extra,
    }


def stream_response(*events):
    return httpx.Response(
        200,
        headers={"content-type": "text/event-stream", "x-request-id": "req-stream"},
        content="".join(f"data: {json.dumps(item)}\n\n" for item in events),
    )
