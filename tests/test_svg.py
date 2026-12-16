"""SVG generation through the public Python image operations."""

import json

import pytest
from image_helpers import client, response

from openai_tools import ImageOptions

SVG = b"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
  <path d="M10 10h100v100z" fill="#123456"/>
</svg>"""


@pytest.mark.parametrize("model", ["gpt-image-2.6-flare", "gpt-image-2.6-sunburst"])
@pytest.mark.parametrize("svg_model", [None, "chosen-author"])
def test_svg_generation_preserves_original_vector_and_request_contract(model, svg_model):
    def handler(request):
        body = json.loads(request.content)
        assert body["output_format"] == "svg"
        assert body["model"] == model
        assert body["n"] == 1
        assert not {"stream", "partial_images", "output_compression", "svg_model"} & body.keys()
        if svg_model is None:
            assert "svg" not in body
        else:
            assert body["svg"] == {"model": svg_model}
        return response(SVG)

    with client(handler) as images:
        result = images.generate(
            "A geometric icon",
            options=ImageOptions(model=model, output_format="svg", svg_model=svg_model),
        )
    assert result.images == (SVG,)
    assert result.output_format == "svg"
    assert result.actual_dimensions == ((1024, 1024),)
    assert result.accounting["estimate"]["estimated_usd"] is None


@pytest.mark.parametrize(
    "controls",
    [
        {"n": 2},
        {"partial_images": 0},
        {"partial_images": 1},
        {"output_compression": 50},
        {"background": "transparent"},
    ],
)
def test_svg_unsupported_controls_fail_before_dispatch(controls):
    with pytest.raises(ValueError):
        ImageOptions(output_format="svg", **controls)


@pytest.mark.parametrize("svg_model", ["", "   ", 123, False])
def test_svg_author_requires_nonempty_model_id(svg_model):
    with pytest.raises(ValueError, match="nonempty model ID"):
        ImageOptions(output_format="svg", svg_model=svg_model)


@pytest.mark.parametrize("output_format", ["png", "jpeg", "webp", "gif"])
def test_svg_author_rejects_other_output_formats(output_format):
    with pytest.raises(ValueError, match="requires SVG output"):
        ImageOptions(output_format=output_format, svg_model="chosen-author")


def test_svg_edit_is_rejected_before_dispatch():
    from image_helpers import picture

    with (
        client(lambda _: pytest.fail("must not dispatch")) as images,
        pytest.raises(ValueError, match="only for generation"),
    ):
        images.edit(
            "icon",
            images=[picture()],
            options=ImageOptions(output_format="svg", svg_model="chosen-author"),
        )


@pytest.mark.parametrize(
    "payload",
    [
        b"<script>alert(1)</script>",
        b"<foreignObject><div>HTML</div></foreignObject>",
        b'<image href="https://untrusted.invalid/image.png"/>',
        b'<image href="data:image/png;base64,AAAA"/>',
        b'<path onload="alert(1)"/>',
        b'<path fill="url(https://untrusted.invalid/a)"/>',
        b'<path style="fill:url(https://untrusted.invalid/a)"/>',
        b'<path style="fill:u\\72l(https://untrusted.invalid/a)"/>',
        b'<path style="fill:var(--color)"/>',
        b'<style>@import "https://untrusted.invalid/a";</style>',
        b'<animate attributeName="fill"/>',
        b'<use href="#loop" id="loop"/>',
        b'<?xml-stylesheet href="https://untrusted.invalid/a"?>',
        b'<path xmlns="http://untrusted.invalid"/>',
        b'<path xml:base="https://untrusted.invalid"/>',
        b"<g>" * 129 + b"</g>" * 129,
    ],
)
def test_active_or_external_svg_is_rejected_without_fetching_and_keeps_usage(payload):
    from openai_tools import ImageError

    calls = []

    def handler(request):
        calls.append(request)
        return response(SVG.replace(b'<path d="M10 10h100v100z" fill="#123456"/>', payload))

    with client(handler) as images, pytest.raises(ImageError) as caught:
        images.generate("icon", options=ImageOptions(output_format="svg"))
    assert len(calls) == 1
    assert caught.value.usage["total_tokens"] == 10
    assert caught.value.accounting["status"] == "invalid_response"
    assert caught.value.accounting["estimate"]["estimated_usd"] is None
    assert "untrusted" not in str(caught.value)


@pytest.mark.parametrize(
    "data",
    [
        b'<!DOCTYPE svg [<!ENTITY a SYSTEM "'
        + b"file"
        + b':///synthetic/external-entity">]>'
        + SVG.split(b"?>")[1],
        b'<!DOCTYPE svg [<!ENTITY a "text">]><svg xmlns="http://www.w3.org/2000/svg">&a;</svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg">',
        b"\xff",
        b'<svg xmlns="http://www.w3.org/2000/svg" width="NaN" height="1024"/>',
        b'<svg xmlns="http://www.w3.org/2000/svg" width="20000" height="1024"/>',
        b'<svg xmlns="http://www.w3.org/2000/svg"/>',
        b"<html/>",
        b" " * 10_000_001,
    ],
)
def test_invalid_svg_documents_are_safe_public_errors(data):
    from openai_tools import ImageError

    with client(lambda _: response(data)) as images, pytest.raises(ImageError):
        images.generate("icon", options=ImageOptions(output_format="svg"))


def test_static_styles_gradients_and_small_vector_viewport_preserve_bytes():
    data = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
    <defs><linearGradient id="ink"><stop offset="0" stop-color="#fff"/></linearGradient></defs>
    <g style="fill:url(#ink);stroke:black;stroke-width:1"><path d="M1 1h10v10z"/></g></svg>"""
    with client(lambda _: response(data)) as images:
        result = images.generate("icon", options=ImageOptions(output_format="svg"))
    assert result.images == (data,)
    assert result.resolved_size == "1024x1024"
    assert result.actual_dimensions == ((24, 24),)


@pytest.mark.parametrize(
    "author", [None, {"model": "unknown", "input_tokens": 2, "output_tokens": 3}]
)
def test_svg_author_usage_is_retained_even_when_output_invalid_or_missing_counts(author):
    import httpx2 as httpx
    from image_helpers import metered_response

    from openai_tools import ImageError

    def handler(request):
        body = metered_response(request).json()
        body["svg_usage"] = author
        return httpx.Response(200, json=body)

    with client(handler) as images, pytest.raises(ImageError) as caught:
        images.generate("icon", options=ImageOptions(output_format="svg"))
    assert caught.value.usage["svg_usage"] == author
    assert caught.value.usage["output_tokens"] == 1000
    assert caught.value.accounting["estimate"]["estimated_usd"] is None
    assert "accounting.estimate" in caught.value.usage["svg_cost_completeness"]


@pytest.mark.parametrize("operation", ["image", "jobs"])
def test_svg_cli_edit_fails_before_creating_state(operation, tmp_path, capsys):
    from image_helpers import picture

    from openai_tools import cli

    source = tmp_path / "input.png"
    source.write_bytes(picture())
    destination = tmp_path / "must-not-exist"
    command = ["image", "edit"] if operation == "image" else ["jobs", "submit", "edit"]
    assert (
        cli.main(
            [
                *command,
                "--prompt",
                "icon",
                "--format",
                "svg",
                "--svg-model",
                "chosen-author",
                "--image",
                str(source),
                "--output-dir",
                str(destination),
            ]
        )
        == 1
    )
    assert "only for generation" in capsys.readouterr().err
    assert not destination.exists()


@pytest.mark.parametrize("operation", [["image", "generate"], ["jobs", "submit", "generate"]])
@pytest.mark.parametrize(
    "output_format, svg_model", [("svg", "chosen-author"), ("svg", " "), ("png", "chosen-author")]
)
def test_svg_author_cli_preflight_is_keyless_and_validates_selection(
    operation, output_format, svg_model, tmp_path, monkeypatch, capsys
):
    from openai_tools import cli

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    destination = tmp_path / "must-not-exist"
    status = cli.main(
        [
            *operation,
            "--prompt",
            "icon",
            "--output-dir",
            str(destination),
            "--format",
            output_format,
            "--svg-model",
            svg_model,
            "--dry-run",
        ]
    )
    output = capsys.readouterr()
    if output_format == "svg" and svg_model.strip() and operation[0] == "image":
        assert status == 0
        assert json.loads(output.out)["options"]["svg"] == {"model": svg_model}
    elif output_format == "svg" and svg_model.strip():
        assert status == 1
        assert "local preflight" in json.loads(output.err)["message"]
    else:
        assert status == 1
        assert "svg_model" in json.loads(output.err)["message"]
    assert not destination.exists()
