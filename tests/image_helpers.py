import base64
import io

import httpx2 as httpx
from PIL import Image

from openai_tools import ImageClient


def picture(mode="RGB", size=(1024, 1024), fmt="PNG"):
    buffer = io.BytesIO()
    Image.new(mode, size).save(buffer, format=fmt)
    return buffer.getvalue()


def response(data=None):
    return httpx.Response(
        200,
        headers={"x-request-id": "req-test"},
        json={
            "created": 1,
            "data": [{"b64_json": base64.b64encode(data or picture()).decode()}],
            "usage": {"total_tokens": 10, "input_tokens": 2, "output_tokens": 8},
        },
    )


def client(handler):
    return ImageClient(
        "test-secret", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def metered_response(request):
    return httpx.Response(
        200,
        headers={"x-request-id": "req-metered"},
        json={
            "created": 1,
            "data": [{"b64_json": base64.b64encode(picture()).decode()}],
            "usage": {
                "input_tokens": 100,
                "input_tokens_details": {"text_tokens": 80, "image_tokens": 20},
                "output_tokens": 1000,
                "total_tokens": 1100,
            },
        },
    )
