"""Session restrictions must be explicit before snapshots, jobs or provider dispatch."""

from uuid import uuid4

import pytest

from openai_tools import ImageOptions, cli
from openai_tools.images.conversation import SessionContext
from openai_tools.images.requests import ImageRequest


@pytest.mark.parametrize("complexity", ["low", "medium"])
def test_session_rejects_complexity_that_would_be_silently_omitted(complexity):
    options = ImageOptions(complexity=complexity)
    assert options.request_parameters()["complexity"] == complexity
    with pytest.raises(ValueError, match="sessions require default high complexity"):
        ImageRequest(
            "A botanical observatory poster", options, session=SessionContext(str(uuid4()))
        )


@pytest.mark.parametrize("size", ["3840x2160", "2160x3840", "1536x864", "2048x2048"])
def test_session_size_restriction_is_clear_before_cli_allocation(tmp_path, capsys, size):
    assert (
        cli.main(
            [
                "sessions",
                "start",
                "--prompt",
                "A botanical observatory poster",
                "--output-dir",
                str(tmp_path / "outputs"),
                "--jobs-dir",
                str(tmp_path / "jobs"),
                "--size",
                size,
                "--dry-run",
            ]
        )
        == 1
    )
    assert "session size must be auto, 1024x1024, 1024x1536 or 1536x1024" in capsys.readouterr().err
    assert not (tmp_path / "jobs").exists()
    assert not (tmp_path / "outputs").exists()
