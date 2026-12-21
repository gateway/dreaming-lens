"""Small Win32 ACL boundary: local metadata and atomic private directory creation."""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

DWORD = ctypes.c_uint32
POINTER = ctypes.c_void_p
FULL_CONTROL = 0x1F01FF
WRITE_RIGHTS = 0xD0156 | 0x50000000  # File writes/deletion/ACL changes and generic write/all.
ERROR = "Windows path ownership or permissions are unsafe; existing data retained."


class _SecurityAttributes(ctypes.Structure):
    _fields_ = [("length", DWORD), ("descriptor", POINTER), ("inherit", ctypes.c_int32)]


class _AclSize(ctypes.Structure):
    _fields_ = [("count", DWORD), ("used", DWORD), ("free", DWORD)]


class _AceHeader(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_ubyte),
        ("flags", ctypes.c_ubyte),
        ("size", ctypes.c_uint16),
        ("mask", DWORD),
    ]


@dataclass(frozen=True)
class Ace:
    kind: int
    flags: int
    mask: int
    sid: str


def validate(owner: str, entries: list[Ace], user: str, *, private: bool, directory: bool) -> None:
    trusted = {user, "S-1-5-18", "S-1-5-32-544"}
    if owner not in trusted or not entries:
        raise ValueError(ERROR)
    inheritable = False
    for entry in entries:
        # OWNER RIGHTS grants only this object's already-validated owner, not a user group.
        principal = owner if entry.sid == "S-1-3-4" else entry.sid
        # Ordinary allow/deny only; no conditional/object ACE guessing.
        if entry.kind not in (0, 1):
            raise ValueError(ERROR)
        if directory and (entry.kind != 0 or principal not in trusted):
            raise ValueError(ERROR)
        if entry.flags & 8:  # INHERIT_ONLY does not grant access to this object.
            continue
        if entry.kind == 0 and principal not in trusted and (private or entry.mask & WRITE_RIGHTS):
            raise ValueError(ERROR)
        if (
            entry.kind == 0
            and entry.sid == user
            and entry.flags & 3 == 3
            and not entry.flags & 4  # NO_PROPAGATE would leave grandchildren unprotected.
            and (entry.mask & FULL_CONTROL == FULL_CONTROL or entry.mask & 0x10000000)
        ):
            inheritable = True
    if directory and not inheritable:
        raise ValueError(ERROR)


def _libraries() -> tuple[Any, Any]:
    if sys.platform != "win32":
        raise OSError("Windows security APIs are unavailable")
    return ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL(
        "advapi32", use_last_error=True
    )


class _Native:
    def __init__(self) -> None:
        kernel, security = _libraries()
        pointer_out = ctypes.POINTER(POINTER)

        def bind(library: Any, name: str, result: Any, args: list[Any]) -> Any:
            function = getattr(library, name)
            function.restype, function.argtypes = result, args
            return function

        boolean = ctypes.c_int32
        self.process = bind(kernel, "GetCurrentProcess", POINTER, [])
        self.close = bind(kernel, "CloseHandle", boolean, [POINTER])
        self.free = bind(kernel, "LocalFree", POINTER, [POINTER])
        self.mkdir = bind(
            kernel,
            "CreateDirectoryW",
            boolean,
            [ctypes.c_wchar_p, ctypes.POINTER(_SecurityAttributes)],
        )
        self.token = bind(security, "OpenProcessToken", boolean, [POINTER, DWORD, pointer_out])
        self.token_info = bind(
            security,
            "GetTokenInformation",
            boolean,
            [POINTER, DWORD, POINTER, DWORD, ctypes.POINTER(DWORD)],
        )
        self.sid_text = bind(security, "ConvertSidToStringSidW", boolean, [POINTER, pointer_out])
        self.descriptor = bind(
            security,
            "ConvertStringSecurityDescriptorToSecurityDescriptorW",
            boolean,
            [ctypes.c_wchar_p, DWORD, pointer_out, ctypes.POINTER(DWORD)],
        )
        self.info = bind(
            security,
            "GetNamedSecurityInfoW",
            DWORD,
            [ctypes.c_wchar_p, DWORD, DWORD, *([pointer_out] * 5)],
        )
        self.valid_acl = bind(security, "IsValidAcl", boolean, [POINTER])
        self.acl_info = bind(
            security, "GetAclInformation", boolean, [POINTER, POINTER, DWORD, DWORD]
        )
        self.ace = bind(security, "GetAce", boolean, [POINTER, DWORD, pointer_out])
        self.user = self._user()

    @staticmethod
    def error() -> OSError:
        if sys.platform != "win32":
            return OSError("Windows security APIs are unavailable")
        return OSError(ctypes.get_last_error(), "Windows security operation failed")

    def sid(self, pointer: POINTER) -> str:
        text = POINTER()
        if not pointer or not self.sid_text(pointer, ctypes.byref(text)):
            raise self.error()
        try:
            return ctypes.wstring_at(text)
        finally:
            self.free(text)

    def _user(self) -> str:
        token = POINTER()
        if not self.token(self.process(), 8, ctypes.byref(token)):  # TOKEN_QUERY
            raise self.error()
        try:
            size = DWORD()
            self.token_info(token, 1, None, 0, ctypes.byref(size))  # TokenUser
            if not size.value:
                raise self.error()
            data = ctypes.create_string_buffer(size.value)
            if not self.token_info(token, 1, data, size, ctypes.byref(size)):
                raise self.error()
            return self.sid(ctypes.cast(data, ctypes.POINTER(POINTER)).contents)
        finally:
            self.close(token)

    def entries(self, acl: POINTER) -> list[Ace]:
        size = _AclSize()
        if not acl or not self.valid_acl(acl):
            raise ValueError(ERROR)
        if not self.acl_info(acl, ctypes.byref(size), ctypes.sizeof(size), 2):  # AclSizeInformation
            raise self.error()
        entries = []
        for index in range(size.count):
            pointer = POINTER()
            if not self.ace(acl, index, ctypes.byref(pointer)):
                raise self.error()
            header = ctypes.cast(pointer, ctypes.POINTER(_AceHeader)).contents
            if header.kind not in (0, 1) or header.size < 16:
                raise ValueError(ERROR)
            assert pointer.value is not None
            sid = POINTER(pointer.value + 8)  # ACCESS_ALLOWED_ACE / ACCESS_DENIED_ACE SID offset.
            sid_header = ctypes.string_at(sid, 2)
            if sid_header[0] != 1 or 8 + 4 * sid_header[1] > header.size - 8:
                raise ValueError(ERROR)
            entries.append(Ace(header.kind, header.flags, header.mask, self.sid(sid)))
        return entries

    def read(self, path: Path) -> tuple[str, list[Ace]]:
        owner, acl, descriptor = POINTER(), POINTER(), POINTER()
        code = self.info(
            str(path),
            1,
            5,
            ctypes.byref(owner),
            None,
            ctypes.byref(acl),
            None,
            ctypes.byref(descriptor),
        )  # File owner + DACL.
        try:
            if code in (2, 3):  # ERROR_FILE_NOT_FOUND / ERROR_PATH_NOT_FOUND, kept distinct.
                raise FileNotFoundError(code, "Windows security metadata unavailable", str(path))
            if code:
                raise OSError(code, "Windows security metadata unavailable")
            return self.sid(owner), self.entries(acl)
        finally:
            if descriptor:
                self.free(descriptor)

    def create(self, path: Path) -> None:
        descriptor = POINTER()
        # Protected DACL: only the token's user, FullControl inherited by files/directories.
        sddl = f"O:{self.user}D:P(A;OICI;FA;;;{self.user})"
        if not self.descriptor(sddl, 1, ctypes.byref(descriptor), None):
            raise self.error()
        try:
            attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor, 0)
            if not self.mkdir(str(path), ctypes.byref(attributes)):
                error = self.error()
                if error.errno != 183:  # ERROR_ALREADY_EXISTS; existing ACL is never changed.
                    raise error
        finally:
            self.free(descriptor)


@cache
def _native() -> _Native:
    return _Native()


def check_acl(path: Path, *, private: bool, directory: bool = False) -> None:
    native = _native()
    owner, entries = native.read(path)
    validate(owner, entries, native.user, private=private, directory=directory)


def create_directory(path: Path) -> None:
    _native().create(path)
