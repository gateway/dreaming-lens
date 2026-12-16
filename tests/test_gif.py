"""Animated GIF behavior at the public Python/SDK seam."""

import io
import json

import pytest
from image_helpers import client, response
from PIL import Image

from openai_tools import ImageOptions


def animation(*, size=(32, 32), durations=(200, 200), loop=0):
    buffer = io.BytesIO()
    frames = [
        Image.new("RGB", size, color=((i * 40) % 256, (i * 70) % 256, 200))
        for i in range(len(durations))
    ]
    frames[0].save(
        buffer,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=list(durations),
        loop=loop,
    )
    return buffer.getvalue()


@pytest.mark.parametrize("model", ["gpt-image-2.6-flare", "gpt-image-2.6-sunburst"])
def test_gif_generation_preserves_animation_and_reports_decoded_metadata(model):
    data = animation()

    def handler(request):
        body = json.loads(request.content)
        assert body["model"] == model
        assert body["output_format"] == "gif"
        assert body["size"] == "auto" and body["n"] == 1
        assert body["frame_count"] == 2 and body["frame_duration_ms"] == 200
        assert not {"stream", "partial_images", "output_compression"} & body.keys()
        return response(data)

    with client(handler) as images:
        result = images.generate(
            "Loop a moving dot",
            options=ImageOptions(model=model, output_format="gif", frame_count=2),
        )
    assert result.images == (data,)
    assert result.actual_dimensions == ((32, 32),)
    assert result.animations == (
        {
            "frame_count": 2,
            "frame_durations_ms": [200, 200],
            "duration_ms": 400,
            "loop": 0,
            "frame_dimensions": [[32, 32], [32, 32]],
        },
    )
    assert result.usage["total_tokens"] == 10


@pytest.mark.parametrize(
    "controls",
    [
        {"frame_count": 1},
        {"frame_count": 17},
        {"frame_count": True},
        {"frame_duration_ms": 19},
        {"frame_duration_ms": 2010},
        {"frame_duration_ms": 205},
        {"frame_duration_ms": 20.0},
        {"n": 2},
        {"partial_images": 0},
        {"partial_images": 1},
        {"output_compression": 50},
        {"background": "transparent"},
        {"size": "1024x1024"},
        {"size": "16x16"},
        {"aspect": "1:1"},
        {"resolution": "1k"},
        {"preset": "draft"},
    ],
)
def test_unsupported_gif_controls_are_rejected_locally(controls):
    with pytest.raises(ValueError):
        ImageOptions(output_format="gif", **controls)


@pytest.mark.parametrize("fmt", ["png", "svg", "webp", "jpeg"])
@pytest.mark.parametrize("controls", [{"frame_count": 2}, {"frame_duration_ms": 200}])
def test_frame_controls_require_gif(fmt, controls):
    with pytest.raises(ValueError, match="frame controls require GIF"):
        ImageOptions(output_format=fmt, **controls)


@pytest.mark.parametrize("overlay", ["mask", "markup"])
def test_gif_edits_reject_unverified_overlay_controls_before_reading_inputs(overlay):
    with (
        client(lambda _: pytest.fail("must not dispatch")) as images,
        pytest.raises(ValueError, match="GIF.*mask.*markup"),
    ):
        images.edit(
            "Loop",
            images=[b"invalid"],
            options=ImageOptions(output_format="gif"),
            **{overlay: b"invalid"},
        )


@pytest.mark.parametrize("model", ["gpt-image-2.6-flare", "gpt-image-2.6-sunburst"])
def test_gif_still_references_retain_arbitrary_order_and_prompt_roles(model):
    from image_helpers import picture

    references = [picture(size=(32, 48)), picture(size=(48, 32), fmt="WEBP")]
    prompt = "Image 1 supplies colors; Image 2 supplies the moving subject. Loop smoothly."

    def handler(request):
        assert request.url.path == "/v1/images/edits"
        assert request.content.index(references[0]) < request.content.index(references[1])
        assert prompt.encode() in request.content
        assert b'name="frame_count"\r\n\r\n2' in request.content
        assert b'name="frame_duration_ms"\r\n\r\n200' in request.content
        assert model.encode() in request.content
        return response(animation())

    with client(handler) as images:
        result = images.edit(
            prompt,
            images=references,
            options=ImageOptions(
                model=model,
                output_format="gif",
                frame_count=2,
            ),
        )
    assert result.output_format == "gif" and result.animations[0]["loop"] == 0


@pytest.mark.parametrize(
    "data,frames",
    [
        (b"not an animation", 2),
        (animation(durations=(200,)), 2),
        (animation(durations=(200, 300)), 2),
        (animation(durations=(200, 200, 200)), 2),
        (animation()[:-30], 2),
        (animation(size=(3000, 3000)), 2),
        (animation(size=(2048, 2048), durations=(200,) * 16), 16),
    ],
    ids=["invalid", "still", "timing", "count", "truncated", "frame-pixels", "total-pixels"],
)
def test_invalid_animation_retains_usage_without_retry(data, frames):
    from openai_tools import ImageError

    calls = []

    def handler(request):
        calls.append(request)
        return response(data)

    with client(handler) as images, pytest.raises(ImageError) as caught:
        images.generate("Loop", options=ImageOptions(output_format="gif", frame_count=frames))
    assert len(calls) == 1
    assert caught.value.request_id == "req-test"
    assert caught.value.usage["total_tokens"] == 10
    assert caught.value.accounting["status"] == "invalid_response"


@pytest.mark.parametrize("frames,delay", [(2, 20), (16, 2000), (None, 200)])
def test_gif_boundary_controls_and_default_frame_count_are_decoded(frames, delay):
    data = animation(durations=(delay,) * (frames or 9), loop=1)
    with client(lambda _: response(data)) as images:
        result = images.generate(
            "Motion",
            options=ImageOptions(
                output_format="gif",
                frame_count=frames,
                frame_duration_ms=delay,
            ),
        )
    assert result.animations[0]["frame_count"] == (frames or 9)
    assert result.animations[0]["loop"] == 1
    assert result.images == (data,)


@pytest.mark.parametrize("end", [119, 127])
def test_truncated_gif_control_blocks_retain_usage_as_safe_image_errors(end):
    from openai_tools import ImageError

    with (
        client(lambda _: response(animation()[:end])) as images,
        pytest.raises(ImageError) as caught,
    ):
        images.generate("Loop", options=ImageOptions(output_format="gif", frame_count=2))
    assert caught.value.usage["total_tokens"] == 10
    assert caught.value.accounting["status"] == "invalid_response"
    assert "unpack" not in str(caught.value)
