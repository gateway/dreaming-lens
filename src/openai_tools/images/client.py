"""Direct, synchronous image operations with no automatic paid retries."""

from __future__ import annotations

import base64
import binascii
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from openai import (
    APIConnectionError,
    APIResponseValidationError,
    APIStatusError,
    APITimeoutError,
    DefaultHttpxClient,
    OpenAI,
)

from ..accounting import AccountingStore
from ..credentials import CredentialError, resolve_key
from .accounting import ImageAccounting
from .gif import inspect_gif
from .inputs import ImageSource as ImageSource
from .inputs import inspect_image
from .inputs import prepare_edit as prepare_edit
from .options import CAPABILITY_VERSION
from .options import DEFAULT_MODEL as DEFAULT_MODEL
from .options import ImageOptions as ImageOptions
from .streaming import ImagePreview as ImagePreview
from .streaming import ImageStream
from .svg import inspect_svg

if TYPE_CHECKING:
    from .requests import ImageRequest


class ImageError(Exception):
    """Safe error text; no provider response body or credentials."""

    def __init__(self, message: str, *, status: int | None = None, request_id: str | None = None):
        super().__init__(message)
        self.status = status
        self.request_id = request_id
        self.usage: dict[str, Any] | None = None
        self.accounting: dict[str, Any] | None = None


@dataclass(frozen=True)
class ImageResult:
    images: tuple[bytes, ...]
    model: str
    output_format: str
    request_id: str | None
    usage: dict[str, Any] | None
    resolved_size: str | None = None
    actual_dimensions: tuple[tuple[int, int], ...] = ()
    requested_dimensions: dict[str, str | int | None] | None = None
    capability_version: str = CAPABILITY_VERSION
    accounting: dict[str, Any] | None = None
    animations: tuple[dict[str, Any], ...] = ()
    session: dict[str, Any] | None = None


def validate_prompt(prompt: str) -> None:
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a nonempty string")


class ImageClient:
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
        self._accounting_store = (
            AccountingStore(accounting_store)
            if isinstance(accounting_store, (str, Path))
            else accounting_store
        )
        self._accounting_run_id = accounting_run_id
        self._client = OpenAI(
            api_key=key.strip(),
            base_url="https://api.openai.com/v1",
            max_retries=0,
            timeout=timeout,
            http_client=http_client or DefaultHttpxClient(follow_redirects=False),
        )

    def __enter__(self) -> ImageClient:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def generate(
        self,
        prompt: str,
        *,
        options: ImageOptions | None = None,
        on_preview: Callable[[ImagePreview], None] | None = None,
    ) -> ImageResult:
        validate_prompt(prompt)
        return self._request("generate", prompt, options or ImageOptions(), on_preview)

    def session_turn(self, request: ImageRequest, *, evidence_dir: Path) -> ImageResult:
        from .conversation import generate_turn

        if request.session is None:
            raise ValueError("session_turn requires explicit session context")
        accounting = ImageAccounting(
            request.options.model, "session", self._accounting_store, self._accounting_run_id
        )
        return generate_turn(self._client, request, accounting, evidence_dir)

    def edit(
        self,
        prompt: str,
        *,
        images: Sequence[ImageSource],
        mask: ImageSource | None = None,
        markup: ImageSource | None = None,
        options: ImageOptions | None = None,
        on_preview: Callable[[ImagePreview], None] | None = None,
    ) -> ImageResult:
        validate_prompt(prompt)
        options = options or ImageOptions()
        options.validate_edit(mask=mask is not None, markup=markup is not None)
        uploads, mask_upload = prepare_edit(images, mask, markup=markup)
        extra: dict[str, Any] = {"image": uploads}
        if mask_upload is not None:
            extra["markup" if markup is not None else "mask"] = mask_upload
        return self._request("edit", prompt, options, on_preview, **extra)

    def _request(
        self,
        operation: str,
        prompt: str,
        options: ImageOptions,
        on_preview: Callable[[ImagePreview], None] | None,
        **extra: Any,
    ) -> ImageResult:
        if on_preview is not None and options.partial_images is None:
            raise ValueError("on_preview requires partial_images streaming opt-in")
        accounting = ImageAccounting(
            options.model, operation, self._accounting_store, self._accounting_run_id
        )
        try:
            raw = self._send(operation, prompt, options, **extra)
        except ImageError as exc:
            exc.accounting = accounting.finish(
                request_id=exc.request_id, usage=None, status="unknown_outcome"
            )
            raise
        if options.partial_images is not None:
            return self._stream_result(raw, operation, options, on_preview, accounting)
        usage = _raw_usage(raw, options)
        try:
            result = _parse_response(raw, options, usage)
        except ImageError as exc:
            exc.usage = usage
            exc.accounting = accounting.finish(
                request_id=exc.request_id, usage=usage, status="invalid_response"
            )
            raise
        receipt = accounting.finish(request_id=result.request_id, usage=usage, status="complete")
        return replace(result, accounting=receipt)

    def _stream_result(
        self,
        raw: Any,
        operation: str,
        options: ImageOptions,
        on_preview: Callable[[ImagePreview], None] | None,
        accounting: ImageAccounting,
    ) -> ImageResult:
        state = ImageStream(operation, options)
        request_id = raw.headers.get("x-request-id")
        try:
            body = state.read(raw, on_preview)
            response = SimpleNamespace(
                data=[SimpleNamespace(b64_json=body.get("b64_json"))], _request_id=request_id
            )
            result = _decode_response(response, options, state.accounting_usage())
        except Exception:
            # Stream I/O and callback failures must retain usage and safe error text.
            error = ImageError(
                "Image stream interrupted or invalid; no retry was made.", request_id=request_id
            )
            error.usage = state.accounting_usage()
            error.accounting = accounting.finish(
                request_id=request_id,
                usage=error.usage,
                status="invalid_response" if state.usage is not None else "unknown_outcome",
            )
            raise error from None
        finally:
            raw.http_response.close()
        receipt = accounting.finish(request_id=request_id, usage=result.usage, status="complete")
        return replace(result, accounting=receipt)

    def _send(self, operation: str, prompt: str, options: ImageOptions, **extra: Any) -> Any:
        try:
            response = getattr(self._client.images.with_raw_response, operation)(
                prompt=prompt, **options.request_parameters(), **extra
            )
        except APITimeoutError:
            raise ImageError(
                "Request timed out; it may have been billed. Check usage before retrying."
            ) from None
        except APIConnectionError:
            raise ImageError(
                "Connection failed; request outcome is unknown. Check before retrying."
            ) from None
        except APIStatusError as exc:
            raise ImageError(
                _rejection_message(exc, options),
                status=exc.status_code,
                request_id=exc.request_id,
            ) from None
        except (APIResponseValidationError, ValueError):
            raise ImageError("OpenAI returned an invalid response; no retry was made.") from None
        return response


def _rejection_message(exc: APIStatusError, options: ImageOptions) -> str:
    if exc.status_code == 401:
        return (
            "OpenAI rejected authentication for the image request. Run dreaming-lens keys check "
            "for a non-generating connection check; review the selected key, project, endpoint "
            "permissions and IP policy. No retry was made."
        )
    if exc.status_code == 403:
        return (
            "OpenAI denied image access. Check project/model permissions and regional policy; "
            "a model discovery check cannot verify image access. No retry was made."
        )
    if (
        options.output_format == "svg"
        and options.svg_model is None
        and exc.status_code == 400
        and exc.code == "missing_required_parameter"
        and exc.param == "svg.model"
    ):
        return (
            "OpenAI requires an SVG author model for this project. Set ImageOptions.svg_model "
            "or --svg-model to an author model supported by your project; no retry was made."
        )
    return "OpenAI rejected the image request. Check model access, settings and quota."


def _raw_usage(raw: Any, options: ImageOptions) -> dict[str, Any] | None:
    try:
        body = raw.http_response.json()
    except ValueError:
        return None
    usage = body.get("usage") if isinstance(body, dict) else None
    if options.output_format == "svg" and isinstance(body, dict):
        return {
            **(usage if isinstance(usage, dict) else {"unparsed_usage": usage}),
            "svg_usage": body.get("svg_usage"),
            "svg_cost_completeness": "SVG author usage retained; see accounting.estimate",
        }
    if usage is None:
        return None
    return usage if isinstance(usage, dict) else {"unparsed_usage": usage}


def _parse_response(raw: Any, options: ImageOptions, usage: dict[str, Any] | None) -> ImageResult:
    try:
        return _decode_response(raw.parse(), options, usage)
    except (APIResponseValidationError, ValueError, AttributeError, TypeError):
        raise ImageError(
            "OpenAI returned an invalid response; no retry was made.",
            request_id=raw.headers.get("x-request-id"),
        ) from None


def _decode_response(
    response: Any, options: ImageOptions, usage: dict[str, Any] | None
) -> ImageResult:
    request_id = getattr(response, "_request_id", None)
    try:
        if not response.data or len(response.data) != options.n:
            raise ValueError("unexpected image count")
        decoded = []
        dimensions = []
        animations = []
        for item in response.data:
            if not item.b64_json:
                raise ValueError("missing base64 image")
            data = base64.b64decode(item.b64_json, validate=True)
            if options.output_format == "svg":
                fmt, actual_size = "svg", inspect_svg(data)
            elif options.output_format == "gif":
                fmt = "gif"
                actual_size, animation = inspect_gif(data, options)
                animations.append(animation)
            else:
                fmt, actual_size, _ = inspect_image(data)
            if (
                fmt != "svg"
                and options.size != "auto"
                and options.size != f"{actual_size[0]}x{actual_size[1]}"
            ):
                raise ValueError("unexpected output dimensions")
            dimensions.append(actual_size)
            if fmt != options.output_format:
                raise ValueError("unexpected output format")
            decoded.append(data)
    except (ValueError, binascii.Error, TypeError, AttributeError):
        raise ImageError(
            "OpenAI returned invalid image data; no automatic retry was made.",
            request_id=request_id,
        ) from None
    return ImageResult(
        tuple(decoded),
        options.model,
        options.output_format,
        request_id,
        usage,
        options.size,
        tuple(dimensions),
        options.requested_dimensions,
        animations=tuple(animations),
    )
