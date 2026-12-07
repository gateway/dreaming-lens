"""Streamed image behavior through the public SDK transport seam."""

import base64
import json

import pytest
from image_helpers import client, picture
from stream_helpers import event, stream_response

from openai_tools import ImageError, ImageOptions


@pytest.mark.parametrize("operation", ["generate", "edit"])
def test_preview_callback_runs_before_transport_reads_the_final_event(operation):
    import httpx2 as httpx

    seen, calls, closed = [], [], []
    prefix = "image_generation" if operation == "generate" else "image_edit"

    class IncrementalStream(httpx.SyncByteStream):
        def __iter__(self):
            partial = event("partial_image", partial_image_index=0)
            partial["type"] = f"{prefix}.partial_image"
            yield f"data: {json.dumps(partial)}\n\n".encode()
            # The final bytes do not exist yet. Buffering the stream would fail here.
            assert len(seen) == 1
            assert seen[0].incomplete is True
            final = event("completed")
            final["type"] = f"{prefix}.completed"
            yield f"data: {json.dumps(final)}\n\n".encode()

        def close(self):
            closed.append(True)

    def handler(request):
        calls.append(request)
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream", "x-request-id": "req-incremental"},
            stream=IncrementalStream(),
        )

    with client(handler) as images:
        extra = {"images": [picture()]} if operation == "edit" else {}
        result = getattr(images, operation)(
            "draw", options=ImageOptions(partial_images=1), on_preview=seen.append, **extra
        )
    assert result.images == (picture(),)
    assert seen[0].request_id == result.request_id == "req-incremental"
    assert len(calls) == 1
    assert closed


def test_stream_previews_are_incomplete_and_final_usage_recorded_once():
    seen = []

    def handler(request):
        body = json.loads(request.content)
        assert body["stream"] is True
        assert body["partial_images"] == 2
        return stream_response(
            event("partial_image", partial_image_index=0),
            event(
                "completed",
                usage={
                    "input_tokens": 100,
                    "input_tokens_details": {"text_tokens": 80, "image_tokens": 20},
                    "output_tokens": 1000,
                    "total_tokens": 1100,
                },
            ),
        )

    with client(handler) as images:
        result = images.generate(
            "draw", options=ImageOptions(partial_images=2), on_preview=seen.append
        )
    assert len(seen) == 1
    assert seen[0].incomplete is True
    assert seen[0].index == 0
    assert seen[0].data == picture()
    assert result.images == (picture(),)
    assert result.request_id == "req-stream"
    assert result.usage["output_tokens"] == 1000
    assert result.accounting["estimate"]["estimated_usd"] is None


@pytest.mark.parametrize(
    "bad_event",
    [
        None,
        {"type": "image_generation.partial_image", "partial_image_index": 1, "b64_json": "bad"},
        {"type": "image_edit.completed", "b64_json": "bad"},
        {"type": "image_generation.partial_image", "partial_image_index": 0, "b64_json": "bad"},
        {"type": "error", "message": "test-secret sensitive prompt"},
    ],
)
def test_broken_stream_keeps_received_preview_and_unknown_accounting(bad_event):
    calls, seen = [], []

    def handler(request):
        calls.append(request)
        events = [event("partial_image", partial_image_index=0)]
        if bad_event is not None:
            events.append(bad_event)
        return stream_response(*events)

    with client(handler) as images, pytest.raises(ImageError) as caught:
        images.generate(
            "sensitive prompt", options=ImageOptions(partial_images=1), on_preview=seen.append
        )
    assert len(seen) == 1
    assert len(calls) == 1
    assert caught.value.request_id == "req-stream"
    assert caught.value.accounting["status"] == "unknown_outcome"
    assert caught.value.accounting["estimate"]["estimated_usd"] is None
    assert "secret" not in str(caught.value)
    assert "sensitive" not in str(caught.value)


@pytest.mark.parametrize("value", [-1, 4, True, "1"])
def test_invalid_preview_count_rejected_locally(value):
    with pytest.raises(ValueError, match="partial_images"):
        ImageOptions(partial_images=value)


def test_multiple_streamed_outputs_rejected_locally():
    with pytest.raises(ValueError, match="n=1"):
        ImageOptions(n=2, partial_images=1)


@pytest.mark.parametrize("fmt", ["png", "webp", "jpeg"])
@pytest.mark.parametrize("overlay", [None, "mask", "markup"])
def test_stream_edit_preserves_reference_order_and_overlay(fmt, overlay):
    references = [picture(size=(1024, 1024)), picture(size=(1024, 1536))]
    extra = {overlay: picture(mode="RGBA")} if overlay else {}

    def handler(request):
        body = request.content
        assert request.url.path == "/v1/images/edits"
        assert body.index(references[0]) < body.index(references[1])
        assert b'name="stream"\r\n\r\ntrue' in body
        assert b'name="partial_images"\r\n\r\n0' in body
        if overlay:
            assert f'name="{overlay}"'.encode() in body
        final = event(
            "completed",
            output_format=fmt,
            b64_json=base64.b64encode(picture(fmt=fmt.upper())).decode(),
        )
        final["type"] = "image_edit.completed"
        return stream_response(final)

    with client(handler) as images:
        result = images.edit(
            "Image 1: colors. Image 2: geometry.",
            images=references,
            options=ImageOptions(partial_images=0, output_format=fmt),
            **extra,
        )
    assert result.output_format == fmt
    assert result.images == (picture(fmt=fmt.upper()),)


def test_final_usage_survives_invalid_final_bytes():
    def handler(request):
        return stream_response(event("completed", b64_json="broken", usage={"total_tokens": 99}))

    with client(handler) as images, pytest.raises(ImageError) as caught:
        images.generate("draw", options=ImageOptions(partial_images=0))
    assert caught.value.usage == {"total_tokens": 99}
    assert caught.value.accounting["usage"] == {"total_tokens": 99}
    assert caught.value.accounting["status"] == "invalid_response"


@pytest.mark.parametrize("failure", ["malformed_json", "read_timeout", "callback"])
def test_stream_failure_closes_transport_and_does_not_retry(failure):
    import httpx2 as httpx

    closed, requests = [], []

    class BrokenStream(httpx.SyncByteStream):
        def __iter__(self):
            yield f"data: {json.dumps(event('partial_image', partial_image_index=0))}\n\n".encode()
            if failure == "malformed_json":
                yield b"data: not-json\n\n"
            else:
                raise httpx.ReadTimeout("test-secret")

        def close(self):
            closed.append(True)

    def handler(request):
        requests.append(request)
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, stream=BrokenStream()
        )

    def preview(received):
        if failure == "callback":
            raise OSError("test-secret")

    with client(handler) as images, pytest.raises(ImageError) as caught:
        images.generate("draw", options=ImageOptions(partial_images=1), on_preview=preview)
    assert len(requests) == 1
    assert closed
    assert caught.value.accounting["estimate"]["estimated_usd"] is None
    assert "test-secret" not in str(caught.value)


def test_final_only_stream_uses_reported_tokens_without_preview_surcharge():
    usage = {
        "input_tokens": 100,
        "input_tokens_details": {"text_tokens": 80, "image_tokens": 20},
        "output_tokens": 1000,
        "total_tokens": 1100,
    }
    with client(lambda r: stream_response(event("completed", usage=usage))) as images:
        result = images.generate("draw", options=ImageOptions(partial_images=0))
    assert result.usage == usage
    assert result.accounting["estimate"]["estimated_usd"] == "0.03056"
