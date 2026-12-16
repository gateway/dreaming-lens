"""Native ACL policy and resource boundaries, with synthetic SIDs and API results."""

import ctypes
import struct
from pathlib import Path

import pytest

from openai_tools import windows_security as security

USER = "S-1-5-21-1-2-3-1001"
USERS = "S-1-5-32-545"
ALLOW = security.Ace(0, 3, security.FULL_CONTROL, USER)
SYSTEM_SID = bytes((1, 1, 0, 0, 0, 0, 0, 5)) + struct.pack("<I", 18)


def acl_native(blobs):
    """Supply OS-owned ACE buffers while exercising the real ctypes parser."""
    buffers = [ctypes.create_string_buffer(blob) for blob in blobs]
    native = security._Native.__new__(security._Native)
    native.error = lambda: OSError(5, "synthetic native failure")
    native.valid_acl = lambda pointer: True

    def information(acl, output, length, kind):
        ctypes.cast(output, ctypes.POINTER(security._AclSize)).contents.count = len(buffers)
        return True

    def ace(acl, index, output):
        ctypes.cast(output, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.addressof(buffers[index])
        return True

    def sid(pointer):
        assert ctypes.string_at(pointer, len(SYSTEM_SID)) == SYSTEM_SID
        return "S-1-5-18"

    native.acl_info, native.ace, native.sid = information, ace, sid
    return native


@pytest.mark.parametrize("user", [USER, "S-1-5-21-1-2-3-500", "S-1-5-21-1-2-3-501"])
def test_private_acl_never_exempts_administrator_or_guest_identity(user):
    owner = security.Ace(0, 3, security.FULL_CONTROL, user)
    with pytest.raises(ValueError, match="permissions"):
        security.validate(
            user, [owner, security.Ace(0, 0, 0x120089, USERS)], user, private=True, directory=False
        )


def test_readable_parent_and_private_directory_have_distinct_acl_requirements():
    readable = [ALLOW, security.Ace(0, 0, 0x1200A9, USERS)]
    security.validate(USER, readable, USER, private=False, directory=False)
    with pytest.raises(ValueError, match="permissions"):
        security.validate(USER, readable, USER, private=True, directory=True)
    security.validate(USER, [ALLOW], USER, private=True, directory=True)


def test_owner_rights_resolves_only_to_the_trusted_object_owner():
    entries = [security.Ace(0, 3, security.FULL_CONTROL, "S-1-3-4")]
    security.validate(USER, entries, USER, private=True, directory=False)
    with pytest.raises(ValueError, match="permissions"):
        security.validate(USER, entries, USER, private=True, directory=True)
    security.validate(USER, [ALLOW, *entries], USER, private=True, directory=True)
    with pytest.raises(ValueError, match="ownership"):
        security.validate(USERS, entries, USER, private=False, directory=False)
    security.validate("S-1-5-18", entries, USER, private=True, directory=False)
    with pytest.raises(ValueError, match="permissions"):
        security.validate("S-1-5-18", entries, USER, private=True, directory=True)


@pytest.mark.parametrize("sid,flags", [(USERS, 3), ("S-1-3-0", 3), ("S-1-3-4", 7)])
def test_owner_rights_does_not_exempt_other_principals_or_nonpropagating_rules(sid, flags):
    with pytest.raises(ValueError, match="permissions"):
        security.validate(
            USER,
            [security.Ace(0, flags, security.FULL_CONTROL, sid)],
            USER,
            private=True,
            directory=True,
        )


@pytest.mark.parametrize(
    "mask", [2, 4, 16, 64, 256, 0x10000, 0x40000, 0x80000, 0x40000000, 0x10000000]
)
def test_ordinary_user_write_delete_or_acl_change_is_rejected_on_ancestors(mask):
    with pytest.raises(ValueError, match="permissions"):
        security.validate(
            USER, [ALLOW, security.Ace(0, 0, mask, USERS)], USER, private=False, directory=False
        )


@pytest.mark.parametrize(
    "entries",
    [
        [],
        [security.Ace(9, 0, 0, USER)],
        [security.Ace(0, 0, security.FULL_CONTROL, USER)],
        [security.Ace(0, 11, security.FULL_CONTROL, USER)],
        [ALLOW, security.Ace(1, 0, 1, USER)],
        [ALLOW, security.Ace(0, 11, security.FULL_CONTROL, USERS)],
        [security.Ace(0, 7, security.FULL_CONTROL, USER)],
    ],
)
def test_private_directory_requires_effective_and_inheritable_user_full_control(entries):
    with pytest.raises(ValueError, match="permissions"):
        security.validate(USER, entries, USER, private=True, directory=True)


def test_untrusted_owner_and_unknown_ace_fail_closed():
    for owner, entries in [(USERS, [ALLOW]), (USER, [ALLOW, security.Ace(5, 8, 0, USER)])]:
        with pytest.raises(ValueError, match="ownership"):
            security.validate(owner, entries, USER, private=False, directory=False)


def test_native_descriptor_is_freed_on_acl_parse_failure():
    native = security._Native.__new__(security._Native)
    freed = []

    def info(path, kind, flags, owner, group, acl, sacl, descriptor):
        for output, value in ((owner, 1), (acl, 2), (descriptor, 3)):
            ctypes.cast(output, ctypes.POINTER(ctypes.c_void_p))[0] = value
        return 0

    native.info = info
    native.sid = lambda pointer: USER
    native.entries = lambda pointer: (_ for _ in ()).throw(ValueError("ACL unavailable"))
    native.free = lambda pointer: freed.append(pointer.value)
    with pytest.raises(ValueError, match="ACL unavailable"):
        native.read(Path("synthetic"))
    assert freed == [3]


@pytest.mark.parametrize("code", [2, 3, 5, 32])
def test_named_security_errors_classify_missing_files_without_hiding_denial(code):
    native = security._Native.__new__(security._Native)
    native.info = lambda *args: code
    error_type = FileNotFoundError if code in (2, 3) else OSError
    with pytest.raises(error_type) as error:
        native.read(Path("synthetic.sqlite3-journal"))
    assert error.value.errno == code
    if code in (2, 3):
        assert error.value.filename == "synthetic.sqlite3-journal"
    else:
        assert not isinstance(error.value, FileNotFoundError)


@pytest.mark.parametrize("code", [183, 5])
def test_atomic_creation_frees_descriptor_and_never_repairs_existing_acl(code):
    native = security._Native.__new__(security._Native)
    native.user = USER
    seen, freed = [], []

    def descriptor(sddl, version, output, length):
        seen.append(sddl)
        ctypes.cast(output, ctypes.POINTER(ctypes.c_void_p))[0] = 1
        return True

    native.descriptor = descriptor
    native.mkdir = lambda path, attributes: False
    native.error = lambda: OSError(code, "synthetic native error")
    native.free = lambda pointer: freed.append(pointer.value)
    if code == 183:
        native.create(Path("synthetic"))
    else:
        with pytest.raises(OSError):
            native.create(Path("synthetic"))
    assert seen == [f"O:{USER}D:P(A;OICI;FA;;;{USER})"]
    assert freed == [1]


def test_native_ace_parser_reads_allow_and_deny_sid_offsets_and_masks():
    native = acl_native(
        [
            struct.pack("<BBHI", 0, 3, 20, security.FULL_CONTROL) + SYSTEM_SID,
            struct.pack("<BBHI", 1, 0, 20, 2) + SYSTEM_SID,
        ]
    )
    assert native.entries(ctypes.c_void_p(1)) == [
        security.Ace(0, 3, security.FULL_CONTROL, "S-1-5-18"),
        security.Ace(1, 0, 2, "S-1-5-18"),
    ]


@pytest.mark.parametrize(
    "kind,size,revision,count",
    [
        (5, 20, 1, 1),
        (0, 12, 1, 1),
        (0, 20, 2, 1),
        (0, 20, 1, 4),
    ],
)
def test_native_ace_parser_rejects_unsupported_or_out_of_bounds_sid(kind, size, revision, count):
    blob = struct.pack("<BBHI", kind, 0, size, 1) + bytes((revision, count)) + SYSTEM_SID[2:]
    with pytest.raises(ValueError, match="permissions"):
        acl_native([blob]).entries(ctypes.c_void_p(1))


@pytest.mark.parametrize("pointer,valid", [(0, True), (1, False)])
def test_native_ace_parser_rejects_null_and_invalid_acl(pointer, valid):
    native = acl_native([])
    native.valid_acl = lambda pointer: valid
    with pytest.raises(ValueError, match="permissions"):
        native.entries(ctypes.c_void_p(pointer))


@pytest.mark.parametrize("operation", ["acl_info", "ace"])
def test_native_acl_api_failure_is_not_treated_as_empty_or_safe(operation):
    native = acl_native([struct.pack("<BBHI", 0, 3, 20, 1) + SYSTEM_SID])
    setattr(native, operation, lambda *args: False)
    with pytest.raises(OSError, match="native failure"):
        native.entries(ctypes.c_void_p(1))


@pytest.mark.parametrize("succeeds", [True, False])
def test_native_token_handle_closes_after_success_or_information_failure(succeeds):
    native = security._Native.__new__(security._Native)
    closed = []
    native.process = lambda: 123
    native.error = lambda: OSError(5, "synthetic token failure")
    sid = ctypes.create_string_buffer(SYSTEM_SID)

    def token(process, access, output):
        assert process == 123 and access == 8
        ctypes.cast(output, ctypes.POINTER(ctypes.c_void_p))[0] = 42
        return True

    def information(token, kind, buffer, length, output):
        assert token.value == 42 and kind == 1
        ctypes.cast(output, ctypes.POINTER(security.DWORD))[0] = ctypes.sizeof(ctypes.c_void_p) * 2
        if buffer is None or not succeeds:
            return False
        ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.addressof(sid)
        return True

    native.token, native.token_info = token, information
    native.sid = lambda pointer: "S-1-5-18" if pointer.value == ctypes.addressof(sid) else None
    native.close = lambda handle: closed.append(handle.value)
    if succeeds:
        assert native._user() == "S-1-5-18"
    else:
        with pytest.raises(OSError, match="token failure"):
            native._user()
    assert closed == [42]


@pytest.mark.parametrize("fails", [True, False])
def test_native_sid_text_allocation_frees_after_conversion_or_python_failure(monkeypatch, fails):
    native = security._Native.__new__(security._Native)
    text = ctypes.create_unicode_buffer(USER)
    freed = []

    def convert(pointer, output):
        ctypes.cast(output, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.addressof(text)
        return True

    native.sid_text = convert
    native.free = lambda pointer: freed.append(pointer.value)
    if fails:
        monkeypatch.setattr(ctypes, "wstring_at", lambda _: (_ for _ in ()).throw(ValueError()))
        with pytest.raises(ValueError):
            native.sid(ctypes.c_void_p(1))
    else:
        assert native.sid(ctypes.c_void_p(1)) == USER
    assert freed == [ctypes.addressof(text)]


def test_acl_fixture_environment_uses_only_inbox_powershell_modules(tmp_path, monkeypatch):
    from entrypoint_helpers import powershell_environment

    monkeypatch.setenv("SYSTEMROOT", str(tmp_path / "Windows"))
    monkeypatch.setenv("PSModulePath", "incompatible-pwsh-modules")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-must-not-reach-acl-script")
    environment = powershell_environment()
    assert environment["PSMODULEPATH"] == str(
        tmp_path / "Windows/System32/WindowsPowerShell/v1.0/Modules"
    )
    assert "OPENAI_API_KEY" not in environment
    assert "PSModulePath" not in environment


def test_detached_cleanup_waits_process_handles_without_signaling_pids(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    from entrypoint_helpers import wait_detached

    (tmp_path / "worker-pids.txt").write_text("123\n456\n")
    calls = []
    api = SimpleNamespace(
        OpenProcess=lambda access, inherit, pid: calls.append((access, inherit, pid)) or pid,
        WaitForSingleObject=lambda handle, timeout: calls.append((handle, timeout)) or 0,
        CloseHandle=lambda handle: calls.append(("close", handle)),
    )
    monkeypatch.setitem(sys.modules, "_winapi", api)
    wait_detached(tmp_path)
    assert calls == [
        (0x100000, False, 123),
        (123, 30000),
        ("close", 123),
        (0x100000, False, 456),
        (456, 30000),
        ("close", 456),
    ]
