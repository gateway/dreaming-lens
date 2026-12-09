import json

import pytest
from image_helpers import client, picture, response

from openai_tools import ImageError, ImageOptions


def test_aspect_and_resolution_resolve_in_the_real_sdk_request():

    def handler(request):
        body = json.loads(request.content)
        assert body["size"] == "1536x864"
        assert body["complexity"] == "low"
        assert body["quality"] == "high"
        assert body["output_compression"] == 75
        assert "aspect" not in body and "resolution" not in body and "preset" not in body
        return response(picture(size=(1536, 864), fmt="WEBP"))

    with client(handler) as images:
        result = images.generate(
            "Robot",
            options=ImageOptions(
                aspect="16:9",
                resolution=1536,
                complexity="low",
                quality="high",
                output_format="webp",
                output_compression=75,
            ),
        )
    assert result.resolved_size == "1536x864"
    assert result.actual_dimensions == ((1536, 864),)


@pytest.mark.parametrize(
    "options",
    [
        {"size": "1024x1024", "aspect": "16:9"},
        {"size": "auto", "aspect": "1:1"},
        {"size": "1024x1024", "resolution": "1k"},
        {"size": "1000x1000"},
        {"size": "512x512"},
        {"size": "3840x3840"},
        {"size": "4096x2048"},
        {"size": "2048x512"},
        {"aspect": "0:1"},
        {"aspect": "4:1"},
        {"resolution": True},
        {"quality": ""},
        {"complexity": "auto"},
        {"model": "unverified-model"},
        {"output_compression": 50},
        {"output_format": "webp", "output_compression": True},
        {"output_format": "jpeg", "output_compression": 101},
    ],
)
def test_invalid_dimension_and_control_combinations_never_reach_transport(options):
    with (
        client(lambda _: pytest.fail("must not send request")) as images,
        pytest.raises(ValueError),
    ):
        images.generate("Robot", options=ImageOptions(**options))


def test_size_mismatch_is_a_safe_failure_without_retry():
    calls = []

    def handler(request):
        calls.append(request)
        return response(picture(size=(1024, 1024)))

    with client(handler) as images, pytest.raises(ImageError, match="invalid image data") as error:
        images.generate("Robot", options=ImageOptions(size="1536x1024"))
    assert len(calls) == 1
    assert error.value.request_id == "req-test"


def test_auto_size_reports_actual_dimensions_and_preserves_positional_api():
    with client(lambda _: response(picture(size=(1536, 1024)))) as images:
        result = images.generate(
            "Robot",
            options=ImageOptions(
                "gpt-image-2.6-sunburst",
                1,
                "auto",
                "max",
                "png",
                "transparent",
            ),
        )
    assert result.resolved_size == "auto"
    assert result.actual_dimensions == ((1536, 1024),)


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({"aspect": "16:9", "resolution": "2k"}, "2048x1152"),
        ({"aspect": "9:16", "resolution": "4k"}, "2160x3840"),
        ({"aspect": "7:5", "resolution": 1536}, "1568x1120"),
        ({"aspect": "3:2", "resolution": 1024}, "1008x672"),
        ({"aspect": "16:9", "resolution": "1k"}, "1280x720"),
        ({"resolution": "4k"}, "2880x2880"),
        ({"aspect": "1001:1000", "resolution": "1k"}, "1024x1024"),
        ({"aspect": "1001:1000", "resolution": "4k"}, "2880x2880"),
        ({"aspect": "1000:1001", "resolution": "4k"}, "2880x2880"),
        ({"aspect": "2001:1000", "resolution": 1}, "1152x576"),
        ({"aspect": "1000:2001", "resolution": 1}, "576x1152"),
        ({"size": "1280x512"}, "1280x512"),
        ({"size": "1536x1024", "aspect": "6:4"}, "1536x1024"),
        ({"preset": "final", "size": "1024x1024", "quality": "low"}, "1024x1024"),
    ],
)
def test_dimension_resolution_is_visible_in_python(options, expected):
    width, height = map(int, expected.split("x"))
    with client(lambda _: response(picture(size=(width, height)))) as images:
        result = images.generate("Robot", options=ImageOptions(**options))
    assert result.resolved_size == expected
    assert result.actual_dimensions == ((width, height),)


def test_preset_overrides_and_multiple_outputs_use_only_provider_controls():
    import base64

    import httpx2 as httpx

    data = picture(fmt="JPEG")

    def handler(request):
        body = json.loads(request.content)
        assert body == {
            "prompt": "Robot",
            "model": "gpt-image-2.6-sunburst",
            "n": 2,
            "size": "1024x1024",
            "quality": "xhigh",
            "complexity": "medium",
            "output_format": "jpeg",
            "background": "opaque",
            "output_compression": 0,
        }
        return httpx.Response(
            200,
            json={
                "created": 1,
                "data": [{"b64_json": base64.b64encode(data).decode()}] * 2,
            },
        )

    with client(handler) as images:
        result = images.generate(
            "Robot",
            options=ImageOptions(
                model="gpt-image-2.6-sunburst",
                preset="final",
                n=2,
                size="1024x1024",
                quality="xhigh",
                complexity="medium",
                output_format="jpeg",
                background="opaque",
                output_compression=0,
            ),
        )
    assert result.images == (data, data)
    assert result.actual_dimensions == ((1024, 1024), (1024, 1024))
    assert result.requested_dimensions == {"size": "1024x1024", "aspect": None, "resolution": None}


def test_edit_controls_reach_the_multipart_sdk_seam():
    def handler(request):
        for name, value in [
            ("complexity", "low"),
            ("output_compression", "100"),
            ("quality", "max"),
        ]:
            assert f'name="{name}"\r\n\r\n{value}\r\n'.encode() in request.content
        return response(picture(fmt="WEBP"))

    with client(handler) as images:
        result = images.edit(
            "Blue",
            images=[picture()],
            options=ImageOptions(
                complexity="low",
                output_format="webp",
                output_compression=100,
                quality="max",
            ),
        )
    assert result.output_format == "webp"
