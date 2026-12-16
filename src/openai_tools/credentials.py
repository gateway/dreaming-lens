"""Explicit input > environment > selected local storage; never scan or migrate keys."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING, cast

from . import credential_file
from .credential_file import CredentialError as CredentialError
from .credential_file import Settings

if TYPE_CHECKING:
    from keyring.backend import KeyringBackend

SERVICE = "openai-tools"
ACCOUNT = "OPENAI_API_KEY"
WINDOWS_SERVICE = "DreamingComputers/DreamingLens/OpenAI/APIKey/v1"


def _service() -> str:
    return WINDOWS_SERVICE if sys.platform == "win32" else SERVICE


def _settings() -> Settings:
    return Settings("windows") if sys.platform == "win32" else credential_file.load()


def _backend() -> KeyringBackend:
    # Explicit native classes avoid keyringrc and third-party backend discovery.
    # Constructors also consume property overrides, so refuse those before import.
    if any("KEYRING_PROPERTY_" in name for name in os.environ) or any(
        name in os.environ
        for name in ("KEYCHAIN_PATH", "PYTHON_KEYRING_BACKEND", "PYTHON_KEYRING_PATH")
    ):
        raise CredentialError("Remove keyring backend/property overrides to use secure storage.")
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring
    elif sys.platform == "linux":
        from keyring.backends.SecretService import Keyring
    elif sys.platform == "win32":
        from .windows_credentials import WindowsKeyring as Keyring
    else:
        raise CredentialError("No native secure storage backend for this platform.")
    factory: Callable[[], KeyringBackend] = Keyring
    backend = factory()
    if sys.platform == "win32":
        cast(Keyring, backend).persist = "local machine"
    if backend.priority <= 0:
        raise CredentialError("Secure storage backend unavailable.")
    return backend


def validate_key(key: str) -> str:
    if not isinstance(key, str):
        raise CredentialError("Invalid API key: expected a nonempty ASCII token.")
    key = key.strip()
    if not key or any(not 33 <= ord(character) <= 126 for character in key):
        raise CredentialError("Invalid API key: use a nonempty ASCII token without whitespace.")
    return key


def selected_storage() -> str:
    return _settings().storage


def select_storage(storage: str) -> None:
    if sys.platform == "win32":
        if storage != "windows":
            raise CredentialError(
                "Windows supports only Windows Credential Manager: "
                "use keys select windows. No plaintext fallback."
            )
        return  # One fixed backend; no settings file or secret read is needed.
    if storage not in ("file", "keychain"):
        raise CredentialError("Select file or keychain storage.")
    current = credential_file.load()
    credential_file.save(Settings(storage, current.key))


def stored_key() -> str | None:
    settings = _settings()
    if settings.storage == "file":
        return settings.key
    try:
        return _backend().get_password(_service(), ACCOUNT)
    except Exception:
        # OS/backend errors can contain sensitive data; never serialize their text.
        raise CredentialError(
            "Could not access OS secure storage. Check its availability and permissions; "
            "stored key presence is unknown. OPENAI_API_KEY remains available for automation."
        ) from None


def resolve_key(explicit: str | None = None) -> str:
    if explicit is not None:
        return validate_key(explicit)
    if "OPENAI_API_KEY" in os.environ:
        return validate_key(os.environ["OPENAI_API_KEY"])
    key = stored_key()
    if key is None:
        raise CredentialError(
            "Set OPENAI_API_KEY or run dreaming-lens keys set in a local terminal. "
            "Use keys select windows on Windows, or keys select keychain on POSIX for OS storage; "
            "no legacy key was accessed or migrated."
        )
    return validate_key(key)


def save_key(key: str) -> None:
    key = validate_key(key)
    settings = _settings()
    if settings.storage == "windows" and len(key) > 1280:
        raise CredentialError("Key exceeds Windows storage limit; previous record unchanged.")
    if settings.storage == "file":
        credential_file.save(Settings("file", key))
        return
    try:
        backend = _backend()
        backend.set_password(_service(), ACCOUNT, key)
        if backend.get_password(_service(), ACCOUNT) != key:
            raise CredentialError("Storage verification failed.")
    except Exception:
        raise CredentialError(
            "Could not save and verify the key in OS secure storage. Stored state is unknown; "
            "replacement may have removed the previous key. Run keys status before retrying."
        ) from None


def remove_key() -> None:
    settings = _settings()
    if settings.storage == "file":
        credential_file.save(Settings("file"))
        return
    try:
        backend = _backend()
        if backend.get_password(_service(), ACCOUNT) is not None:
            backend.delete_password(_service(), ACCOUNT)
        if backend.get_password(_service(), ACCOUNT) is not None:
            raise CredentialError("Removal verification failed.")
    except Exception:
        raise CredentialError(
            "Could not remove and verify the key in OS secure storage. Stored state is unknown."
        ) from None
