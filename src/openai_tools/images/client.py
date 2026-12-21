"""Standalone SDK construction and opt-in sessions around the shared image engine."""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, Any

from openai import DefaultHttpxClient, OpenAI

from ..accounting import AccountingStore
from ..credentials import CredentialError, resolve_key
from .accounting import ImageAccounting
from .engine import ImageEngine
from .engine import ImageError as ImageError
from .engine import ImageResult as ImageResult
from .engine import validate_prompt as validate_prompt
from .inputs import ImageSource as ImageSource
from .inputs import prepare_edit as prepare_edit
from .options import DEFAULT_MODEL as DEFAULT_MODEL
from .options import ImageOptions as ImageOptions
from .streaming import ImagePreview as ImagePreview

if TYPE_CHECKING:
    from .requests import ImageRequest


class ImageClient(ImageEngine):
    """Owns its SDK/HTTP client. Close explicitly or use a with statement.

    http_client is an optional SDK-compatible transport for offline tests or custom
    networking. Ownership transfers to this object. The API destination stays fixed.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout: float = 300,
        http_client: Any = None,
        accounting_store: AccountingStore | str | Path | None = None,
        accounting_run_id: str | None = None,
    ) -> None:
        try:
            key = resolve_key(api_key)
        except CredentialError as exc:
            raise ImageError(str(exc)) from None
        if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive finite number of seconds")
        store = (
            AccountingStore(accounting_store)
            if isinstance(accounting_store, (str, Path))
            else accounting_store
        )
        client = OpenAI(
            api_key=key.strip(),
            base_url="https://api.openai.com/v1",
            max_retries=0,
            timeout=timeout,
            http_client=http_client or DefaultHttpxClient(follow_redirects=False),
        )

        super().__init__(client, accounting_store=store, accounting_run_id=accounting_run_id)

    def session_turn(self, request: ImageRequest, *, evidence_dir: Path) -> ImageResult:
        from .conversation import generate_turn

        if request.session is None:
            raise ValueError("session_turn requires explicit session context")
        accounting = ImageAccounting(
            request.options.model, "session", self._accounting_store, self._accounting_run_id
        )
        return generate_turn(self._client, request, accounting, evidence_dir)
