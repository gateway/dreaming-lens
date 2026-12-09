import io

import pytest
from image_helpers import client, picture, response
from PIL import Image

from openai_tools import ImageOptions


def test_markup_preserves_three_reference_numbers_and_prompt():
    references = [picture(), picture(fmt="JPEG"), picture(fmt="WEBP")]
    overlay = picture(mode="RGBA")
    prompt = "Use Image 3's lettering on Image 1; follow Image 2's proportions. Remove markup."

    def handler(request):
        body = request.read()
        assert request.url.path == "/v1/images/edits"
        assert prompt.encode() in body
        assert body.index(references[0]) < body.index(references[1]) < body.index(references[2])
        assert b'filename="reference-3.webp"' in body
        assert b'name="markup"' in body and overlay in body
        assert b'name="mask"' not in body
        return response()

    with client(handler) as images:
        result = images.edit(prompt, images=references, markup=overlay, options=ImageOptions())
    assert result.images == (references[0],)


@pytest.mark.parametrize(
    "overlay,extra,match",
    [
        (picture(), {}, "transparent pixels"),
        (picture(mode="RGBA", size=(8, 8)), {}, "dimensions"),
        (picture(fmt="JPEG"), {}, "transparent PNG"),
        (picture(mode="RGBA"), {"mask": picture(mode="RGBA")}, "cannot be combined"),
    ],
)
def test_invalid_markup_fails_before_dispatch(overlay, extra, match):
    with (
        client(lambda _: pytest.fail("must not dispatch")) as images,
        pytest.raises(ValueError, match=match),
    ):
        images.edit("Recolor", images=[picture()], markup=overlay, **extra)


def test_markup_dimensions_follow_exif_orientation_without_reencoding():
    buffer = io.BytesIO()
    base = Image.new("RGB", (16, 32))
    exif = base.getexif()
    exif[274] = 6
    base.save(buffer, format="JPEG", exif=exif)
    original = buffer.getvalue()
    overlay = picture(mode="RGBA", size=(32, 16))

    def handler(request):
        assert original in request.read() and overlay in request.read()
        return response()

    with client(handler) as images:
        images.edit("Recolor", images=[original], markup=overlay)


def test_markup_rejects_oversized_first_image_before_dispatch():
    with (
        client(lambda _: pytest.fail("must not dispatch")) as images,
        pytest.raises(ValueError, match="16,777,216"),
    ):
        images.edit(
            "Recolor",
            images=[picture(size=(4096, 4097))],
            markup=picture(mode="RGBA", size=(4096, 4097)),
        )


def test_animated_reference_is_rejected_in_raster_edit_workflow():
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), "red").save(
        buffer,
        format="WEBP",
        save_all=True,
        append_images=[Image.new("RGB", (16, 16), "blue")],
        duration=100,
    )
    with (
        client(lambda _: pytest.fail("must not dispatch")) as images,
        pytest.raises(ValueError, match="single-frame"),
    ):
        images.edit("Recolor", images=[buffer.getvalue()])


def test_markup_size_limit_uses_documented_50_mb_before_dispatch(tmp_path):
    overlay = tmp_path / "large.png"
    with overlay.open("wb") as output:
        output.write(picture(mode="RGBA"))
        output.truncate(50_000_000)
    with (
        client(lambda _: pytest.fail("must not dispatch")) as images,
        pytest.raises(ValueError, match="under 50 MB"),
    ):
        images.edit("Recolor", images=[picture()], markup=overlay)
