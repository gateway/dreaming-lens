"""Explicit input > environment > selected local storage; never scan or migrate keys."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING

from . import credential_file
from .credential_file import CredentialError as CredentialError
from .credential_file import Settings

if TYPE_CHECKING:
    from keyring.backend import KeyringBackend

SERVICE = "openai-tools"
ACCOUNT = "OPENAI_API_KEY"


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
    else:
        raise CredentialError("Secure storage supports macOS Keychain and Linux Secret Service.")
    factory: Callable[[], KeyringBackend] = Keyring
    backend = factory()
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
    return credential_file.load().storage


def select_storage(storage: str) -> None:
    if storage not in ("file", "keychain"):
        raise CredentialError("Select file or keychain storage.")
    current = credential_file.load()
    credential_file.save(Settings(storage, current.key))


def stored_key() -> str | None:
    settings = credential_file.load()
    if settings.storage == "file":
        return settings.key
    try:
        return _backend().get_password(SERVICE, ACCOUNT)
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
            "For an existing OS key, explicitly run dreaming-lens keys select keychain; "
            "no legacy key was accessed or migrated."
        )
    return validate_key(key)


def save_key(key: str) -> None:
    key = validate_key(key)
    settings = credential_file.load()
    if settings.storage == "file":
        credential_file.save(Settings("file", key))
        return
    try:
        backend = _backend()
        backend.set_password(SERVICE, ACCOUNT, key)
        if backend.get_password(SERVICE, ACCOUNT) != key:
            raise CredentialError("Storage verification failed.")
    except Exception:
        raise CredentialError(
            "Could not save and verify the key in OS secure storage. Stored state is unknown; "
            "replacement may have removed the previous key. Run keys status before retrying."
        ) from None


def remove_key() -> None:
    settings = credential_file.load()
    if settings.storage == "file":
        credential_file.save(Settings("file"))
        return
    try:
        backend = _backend()
        if backend.get_password(SERVICE, ACCOUNT) is not None:
            backend.delete_password(SERVICE, ACCOUNT)
        if backend.get_password(SERVICE, ACCOUNT) is not None:
            raise CredentialError("Removal verification failed.")
    except Exception:
        raise CredentialError(
            "Could not remove and verify the key in OS secure storage. Stored state is unknown."
        ) from None
