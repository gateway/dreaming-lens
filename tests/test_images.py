import base64
import json

import httpx2 as httpx
import pytest
from image_helpers import client, picture, response

from openai_tools import ImageClient, ImageError, ImageOptions


def test_generation_returns_bytes_and_metadata_without_using_cli(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://untrusted.invalid")

    def handler(request):
        assert str(request.url) == "https://api.openai.com/v1/images/generations"
        assert request.headers["authorization"] == "Bearer test-secret"
        body = json.loads(request.content)
        assert body["prompt"] == "A robot"
        assert body["model"] == "gpt-image-2.6-flare"
        assert "response_format" not in body
        return response()

    with client(handler) as images:
        result = images.generate("A robot")
    assert result.images == (picture(),)
    assert result.request_id == "req-test"
    assert result.usage["total_tokens"] == 10


def test_edit_uploads_multiple_original_images_and_mask(tmp_path):
    png, jpeg, mask = picture(), picture(fmt="JPEG"), picture(mode="RGBA")
    path = tmp_path / "reference.jpg"
    path.write_bytes(jpeg)

    def handler(request):
        assert request.url.path == "/v1/images/edits"
        assert "multipart/form-data" in request.headers["content-type"]
        assert png in request.content and jpeg in request.content and mask in request.content
        assert b'name="mask"' in request.content
        return response()

    with client(handler) as images:
        assert images.edit("Recolor", images=[png, path], mask=mask).images == (png,)


@pytest.mark.parametrize("mask", [picture(), picture(mode="RGBA", size=(8, 8))])
def test_bad_masks_fail_before_request(mask):
    with (
        client(lambda _: pytest.fail("must not send request")) as images,
        pytest.raises(ValueError),
    ):
        images.edit("Recolor", images=[picture()], mask=mask)


@pytest.mark.parametrize("status", [401, 429, 500])
def test_failed_paid_requests_are_not_retried_and_body_is_not_exposed(status):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            status,
            headers={"x-request-id": "req-failed"},
            json={"error": {"message": "test-secret"}},
        )

    with client(handler) as images, pytest.raises(ImageError) as error:
        images.generate("Robot")
    assert len(calls) == 1
    assert error.value.status == status
    assert error.value.request_id == "req-failed"
    assert "test-secret" not in str(error.value)


def test_timeout_does_not_retry():
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("test-secret")

    with client(handler) as images, pytest.raises(ImageError, match="may have been billed"):
        images.generate("Robot")
    assert len(calls) == 1


@pytest.mark.parametrize(
    "data",
    [
        [],
        [{"url": "https://untrusted.invalid/image"}],
        [{"b64_json": "!!!!"}],
        [{"b64_json": base64.b64encode(b"not an image").decode()}],
    ],
)
def test_invalid_responses_are_rejected_without_fetching_urls(data):
    def handler(request):
        assert request.url.host == "api.openai.com"
        return httpx.Response(200, json={"created": 1, "data": data})

    with client(handler) as images, pytest.raises(ImageError, match="invalid image data"):
        images.generate("Robot")


def test_environment_key_and_missing_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ImageError, match="OPENAI_API_KEY"):
        ImageClient()
    monkeypatch.setenv("OPENAI_API_KEY", "env-secret")

    def handler(request):
        assert request.headers["authorization"] == "Bearer env-secret"
        return response()

    with ImageClient(http_client=httpx.Client(transport=httpx.MockTransport(handler))) as images:
        images.generate("Robot")


@pytest.mark.parametrize(
    "options",
    [
        {"n": True},
        {"n": 0},
        {"size": "garbage"},
        {"background": "transparent", "output_format": "jpeg"},
    ],
)
def test_invalid_options(options):
    with pytest.raises(ValueError):
        ImageOptions(**options)


@pytest.mark.parametrize("fmt", ["JPEG", "WEBP"])
def test_requested_output_format_preserves_bytes(fmt):
    data = picture(fmt=fmt)
    with client(lambda _: response(data)) as images:
        result = images.generate("Robot", options=ImageOptions(output_format=fmt.lower()))
    assert result.images == (data,)
    assert result.output_format == fmt.lower()


def test_non_json_response_is_a_safe_library_error():
    with (
        client(lambda _: httpx.Response(200, text="private-key")) as images,
        pytest.raises(ImageError) as error,
    ):
        images.generate("Robot")
    assert "private-key" not in str(error.value)


def test_empty_inputs_fail_before_a_paid_call():
    with client(lambda _: pytest.fail("must not send")) as images:
        with pytest.raises(ValueError):
            images.generate(" ")
        with pytest.raises(ValueError):
            images.edit("Robot", images=[])


def test_historical_image_source_type_import_supports_public_edit_calls():
    from openai_tools.images import ImageSource

    source: ImageSource = picture()
    with client(lambda _: response()) as images:
        result = images.edit("Blue", images=[source])
    assert result.images == (source,)


def test_truncated_jpeg_reference_is_rejected_before_dispatch():
    truncated = picture(fmt="JPEG", size=(1024, 1024))[:-100]
    with (
        client(lambda _: pytest.fail("corrupt reference must not dispatch")) as images,
        pytest.raises(ValueError, match="invalid"),
    ):
        images.edit("Recolor the observatory", images=[truncated])


def test_truncated_jpeg_provider_output_keeps_usage_but_fails_validation():
    truncated = picture(fmt="JPEG", size=(1024, 1024))[:-100]

    def handler(_):
        return httpx.Response(
            200,
            json={
                "created": 1,
                "data": [{"b64_json": base64.b64encode(truncated).decode()}],
                "usage": {"input_tokens": 10, "output_tokens": 2, "total_tokens": 12},
            },
        )

    with client(handler) as images, pytest.raises(ImageError, match="invalid image data") as error:
        images.generate("An observatory", options=ImageOptions(output_format="jpeg"))
    assert error.value.usage["total_tokens"] == 12
