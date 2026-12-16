"""Owner-only, unencrypted credential settings outside projects and plugin caches."""

from __future__ import annotations

import json
import os
import secrets
import stat
import sys
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path


class CredentialError(ValueError):
    """Only fixed, credential-free messages may cross this boundary."""


@dataclass(frozen=True)
class Settings:
    storage: str = "file"
    key: str | None = None


NAME = "credentials.json"
MAX_RECORD_BYTES = 16384
ERROR = (
    "Credential settings are unsafe, corrupt or inaccessible. Check ownership, symlinks and "
    "permissions of $HOME/.config/dreaming-lens (0700) and credentials.json (0600). "
    "No storage fallback or automatic migration was attempted."
)


def _directory(parent: int, name: str, *, private: bool = False) -> int:
    if sys.platform == "win32":
        raise CredentialError("Plaintext credential files are unavailable on Windows.")
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    info = os.fstat(fd)
    mode = stat.S_IMODE(info.st_mode)
    sticky_system = info.st_uid == 0 and bool(mode & stat.S_ISVTX)
    safe = info.st_uid in (0, os.getuid()) and (not mode & 0o022 or sticky_system)
    if private:
        safe = info.st_uid == os.getuid() and mode == 0o700
    if not safe:
        os.close(fd)
        raise ValueError(ERROR)
    return fd


@contextmanager
def _location(*, create: bool = False) -> Iterator[int | None]:
    if sys.platform == "win32":
        raise CredentialError("Plaintext credential files are unavailable on Windows.")
    fd = -1
    try:
        home = Path.home()
        if not home.is_absolute() or ".." in home.parts:
            raise ValueError(ERROR)
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        for name in home.parts[1:]:
            child = _directory(fd, name)
            os.close(fd)
            fd = child
        if os.fstat(fd).st_uid != os.getuid():
            raise ValueError(ERROR)
        for name in (".config", "dreaming-lens"):
            if create:
                with suppress(FileExistsError):
                    os.mkdir(name, 0o700, dir_fd=fd)
            try:
                child = _directory(fd, name, private=name == "dreaming-lens")
            except FileNotFoundError:
                yield None
                return
            os.close(fd)
            fd = child
        yield fd
    except (OSError, ValueError):
        raise CredentialError(ERROR) from None
    finally:
        if fd >= 0:
            os.close(fd)


def _read(fd: int) -> Settings:
    if sys.platform == "win32":
        raise CredentialError("Plaintext credential files are unavailable on Windows.")
    try:
        key_fd = os.open(NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        return Settings()
    with os.fdopen(key_fd, "r", encoding="ascii") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1
            or info.st_size > MAX_RECORD_BYTES
        ):
            raise ValueError(ERROR)
        value = json.loads(stream.read(MAX_RECORD_BYTES + 1))
    if not isinstance(value, dict) or set(value) != {"version", "storage", "key"}:
        raise ValueError(ERROR)
    storage, key = value["storage"], value["key"]
    if type(value["version"]) is not int or value["version"] != 1:
        raise ValueError(ERROR)
    if storage not in ("file", "keychain"):
        raise ValueError(ERROR)
    if key is not None and (
        not isinstance(key, str) or not key or any(not 33 <= ord(c) <= 126 for c in key)
    ):
        raise ValueError(ERROR)
    return Settings(storage, key)


def load() -> Settings:
    if sys.platform == "win32":
        raise CredentialError("Plaintext credential files are unavailable on Windows.")
    with _location() as fd:
        return Settings() if fd is None else _read(fd)


def save(settings: Settings) -> None:
    if sys.platform == "win32":
        raise CredentialError("Plaintext credential files are unavailable on Windows.")
    record = json.dumps({"version": 1, "storage": settings.storage, "key": settings.key})
    if len(record.encode("ascii")) > MAX_RECORD_BYTES:
        raise CredentialError("Key exceeds local file storage limit; previous record unchanged.")
    with _location(create=True) as fd:
        assert fd is not None
        _read(fd)  # Never overwrite unsafe or corrupt existing settings.
        temporary = f".credentials-{secrets.token_hex(16)}"
        try:
            key_fd = os.open(
                temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd
            )
            with os.fdopen(key_fd, "w", encoding="ascii") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(record)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, NAME, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=fd)
