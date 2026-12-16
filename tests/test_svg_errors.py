"""Actionable SVG author errors through the real SDK and public CLI."""

import json

import httpx2 as httpx
import pytest
from image_helpers import client

from openai_tools import ImageClient, ImageError, ImageOptions, cli

MISSING_AUTHOR = {"code": "missing_required_parameter", "param": "svg.model"}


def test_missing_svg_author_is_actionable_safe_and_never_retried(tmp_path, monkeypatch, capsys):
    calls = []

    def handler(request):
        calls.append(request)
        body = json.loads(request.content)
        assert body["output_format"] == "svg" and "svg" not in body
        return httpx.Response(
            400,
            headers={"x-request-id": "req-svg-missing-author"},
            json={"error": {**MISSING_AUTHOR, "message": "private-provider-message"}},
        )

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "offline", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "icon",
                "--format",
                "svg",
                "--output-dir",
                str(tmp_path),
            ]
        )
        == 1
    )
    error = json.loads(capsys.readouterr().err)
    assert len(calls) == 1
    assert error["request_id"] == "req-svg-missing-author"
    assert "--svg-model" in error["message"]
    assert "ImageOptions.svg_model" in error["message"]
    assert "private-provider-message" not in json.dumps(error)
    assert not list(tmp_path.rglob("*.svg"))


@pytest.mark.parametrize(
    "status, detail, options",
    [
        (400, MISSING_AUTHOR, {"output_format": "svg"}),
        (403, MISSING_AUTHOR, {"output_format": "svg"}),
        (400, {**MISSING_AUTHOR, "code": "invalid_value"}, {"output_format": "svg"}),
        (400, {**MISSING_AUTHOR, "param": "model"}, {"output_format": "svg"}),
        (400, MISSING_AUTHOR, {}),
        (400, MISSING_AUTHOR, {"output_format": "svg", "svg_model": "synthetic-author"}),
        (400, {}, {"output_format": "svg"}),
        (400, "private-provider-message", {"output_format": "svg"}),
        (400, None, {"output_format": "svg"}),
    ],
)
def test_only_exact_omitted_svg_author_rejection_gets_selection_hint(status, detail, options):
    with (
        client(lambda _: httpx.Response(status, json={"error": detail})) as images,
        pytest.raises(ImageError) as caught,
    ):
        images.generate("icon", options=ImageOptions(**options))
    expected = status == 400 and detail == MISSING_AUTHOR and options == {"output_format": "svg"}
    assert ("--svg-model" in str(caught.value)) is expected
    assert caught.value.status == status
    assert "private-provider-message" not in str(caught.value)
