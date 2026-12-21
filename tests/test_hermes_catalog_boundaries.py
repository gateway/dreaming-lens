"""Registered native workflow against pinned host contracts and offline real SDKs."""

import base64
import contextlib
import contextvars
import hashlib
import importlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
from image_helpers import picture
from test_hermes_catalog import SECRET, load_plugin, register, sdk_backend
from test_hermes_catalog import catalog as catalog


def workflow_transport(state, backend):
    def transport(request):
        state.requests.append(request)
        assert request.headers["authorization"] == "Bearer " + state.active.get()["key"]
        assert set(request.headers) == {
            "host",
            "accept",
            "authorization",
            "x-stainless-raw-response",
            "content-type",
            "content-length",
        }
        assert str(request.url) in {
            "https://api.openai.com/v1/images/generations",
            "https://api.openai.com/v1/images/edits",
        }
        if state.failure:
            raise state.failure
        if state.status == "network":
            raise backend.ConnectError("synthetic-private-key", request=request)
        if state.status != 200:
            return backend.Response(
                state.status,
                json={"error": {"message": "private-error"}},
                headers={"location": "https://unapproved.invalid/"},
            )
        return backend.Response(
            200,
            json={
                "data": [{"b64_json": base64.b64encode(state.original).decode()}],
                "usage": state.usage,
            },
            headers={"x-request-id": "provider-private-id"},
        )

    return transport


@pytest.fixture
def native_workflow(catalog, monkeypatch, tmp_path, caplog):
    caplog.set_level("INFO")
    active = contextvars.ContextVar("synthetic_local_session")
    requests, reads, prompts = [], [], []
    backend = sdk_backend()
    original = picture(size=(2048, 1152))
    state = SimpleNamespace(
        active=active,
        requests=requests,
        reads=reads,
        prompts=prompts,
        answer="approve_once",
        after_prompt=lambda: None,
        status=200,
        original=original,
        interrupted=False,
        viewers=1,
        failure=None,
        usage={
            "input_tokens": 10,
            "input_tokens_details": {"text_tokens": 10, "image_tokens": 0},
            "output_tokens": 20,
            "total_tokens": 30,
        },
    )
    monkeypatch.setitem(
        sys.modules,
        "gateway.session_context",
        SimpleNamespace(
            bound_session_key=lambda: active.get()["route"],
            bound_session_env=lambda name: active.get()["env"].get(name, ""),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "tools.context",
        SimpleNamespace(
            is_interrupted=lambda: state.interrupted,
            host_feature_enabled=lambda feature: active.get().get("hosted") is not True,
        ),
    )

    def secret(name):
        reads.append((active.get()["home"], name))
        return active.get()["key"]

    monkeypatch.setitem(
        sys.modules,
        "agent.secret_scope",
        SimpleNamespace(
            current_secret_scope=lambda: {SECRET: active.get()["key"]},
            current_secret_scope_home=lambda: active.get().get("secret_home", active.get()["home"]),
            get_secret=secret,
        ),
    )

    transport = workflow_transport(state, backend)
    monkeypatch.setattr(backend, "HTTPTransport", lambda **kw: backend.MockTransport(transport))
    plugin = load_plugin(catalog, monkeypatch)

    class State:
        @property
        def data_dir(self):
            return Path(active.get()["home"]) / "plugin-data/lens"

    def create(profile="alpha", session="session-a"):
        home = str(tmp_path / profile)
        scope = {
            "home": home,
            "key": "synthetic-" + profile,
            "route": "local:" + session,
            "env": {
                "HERMES_SESSION_PLATFORM": "local",
                "HERMES_SESSION_CHAT_ID": session,
                "HERMES_SESSION_ID": "agent-" + session,
            },
        }
        commands = {}

        def choice(question, choices):
            prompts.append((question, choices))
            state.after_prompt()
            return state.answer

        ctx = SimpleNamespace(
            state=State(),
            profile_name="default",
            session_surface=lambda: "local",
            session_source=lambda: "",
            session_viewers=lambda: [{}] * state.viewers,
            fork_origin=lambda: "",
            turn_origin=lambda: None,
            current_cron_execution=lambda: None,
            in_delegated_child=lambda **kw: False,
            ask_choice=choice,
            register_command=lambda name, handler, **kw: commands.setdefault(name, handler),
        )
        with bind(scope):
            tools, _ = register(plugin, ctx)
        return SimpleNamespace(scope=scope, ctx=ctx, tools=tools, commands=commands)

    @contextlib.contextmanager
    def bind(scope):
        token = active.set(scope)
        try:
            yield
        finally:
            active.reset(token)

    def call(host, name, args):
        with bind(host.scope):
            return json.loads(host.tools["dreaming_lens_" + name].handler(args))

    def command(host, action, record_id):
        with bind(host.scope):
            return json.loads(
                host.commands["lens"](
                    action + " " + record_id,
                    session_id=host.scope["env"]["HERMES_SESSION_ID"],
                    session_key=host.scope["route"],
                    platform="local",
                )
            )

    state.create, state.bind, state.call, state.command, state.plugin = (
        create,
        bind,
        call,
        command,
        plugin,
    )
    return state


def preview(host, workflow, request="request-a", **extra):
    return workflow.call(
        host,
        "preflight",
        {
            "request_id": request,
            "operation": "generate",
            "prompt": "Paint an observatory at blue hour",
            "options": {"size": "2048x1152", "quality": "high", "complexity": "high"},
            **extra,
        },
    )


def test_registered_workflow_generates_then_edits_exact_original(native_workflow, monkeypatch):
    w = native_workflow
    for name in ("OPENAI_API_KEY", "OPENAI_ADMIN_KEY", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID"):
        monkeypatch.setenv(name, "ambient-must-not-travel")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://unapproved.invalid")
    monkeypatch.setenv("HTTPS_PROXY", "https://unapproved.invalid")
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", "X-Unapproved: ambient-must-not-travel")
    a = w.create()
    first = preview(a, w)
    assert first["state"] == "preview"
    assert first["estimated_usd"] is None and first["balance"] == "unknown"
    assert not w.requests and not w.reads
    result = w.command(a, "approve", first["id"])
    assert result["state"] == "complete"
    path = Path(result["original_path"])
    assert path.read_bytes() == w.original
    assert result["sha256"] == hashlib.sha256(w.original).hexdigest()
    assert result["receipt"]["estimate"]["status"] == "estimated"
    assert result["receipt"]["request_id"] is None
    assert len(w.requests) == len(w.prompts) == 1
    question, choices = w.prompts[0]
    assert first["id"] in question and "2048x1152" in question and "unknown" in question
    assert choices[0]["value"] == "cancel"
    assert "synthetic-alpha" not in question
    second = preview(a, w, "request-edit", operation="edit", reference_id=first["id"])
    edited = w.command(a, "approve", second["id"])
    assert edited["reference_id"] == first["id"]
    assert w.original in w.requests[1].content
    assert b'name="image[]"' in w.requests[1].content
    assert len(w.requests) == len(w.prompts) == 2
    for tool in ("status", "accounting"):
        report = w.call(a, tool, {"id": first["id"]})
        if tool == "status":
            assert report["original_path"] == result["original_path"]
        else:
            assert "original_path" not in report
        assert report["receipt"]["usage"]["total_tokens"] == 30
    assert path.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("proof", [True, "synthetic-proof", {"approved": True}])
def test_model_proof_cannot_authorize_spending(native_workflow, proof):
    w = native_workflow
    a = w.create()
    result = preview(a, w, approval=proof)
    assert result["category"] == "invalid_request"
    assert not w.reads and not w.requests and not w.prompts


@pytest.mark.parametrize("answer", [None, "cancel", "always", "session", True])
def test_only_fresh_explicit_once_choice_can_dispatch(native_workflow, answer):
    w = native_workflow
    a = w.create()
    w.answer = answer
    first = preview(a, w)
    assert w.command(a, "approve", first["id"])["state"] == "cancelled"
    w.answer = "approve_once"
    assert w.command(a, "approve", first["id"])["state"] == "cancelled"
    assert len(w.prompts) == 1 and not w.requests and not w.reads


def test_owner_isolation_in_shared_profile_and_separate_profiles(native_workflow):
    w = native_workflow
    a, other_session, other_profile = w.create(), w.create(session="session-b"), w.create("beta")
    first = preview(a, w)
    for b in (other_session, other_profile):
        assert w.call(b, "status", {"id": first["id"]})["category"] == "request_unavailable"
        assert w.command(b, "approve", first["id"])["category"] == "request_unavailable"
        assert (
            preview(b, w, "edit-other", operation="edit", reference_id=first["id"])["category"]
            == "request_unavailable"
        )
    assert not w.requests and not w.prompts


def test_duplicate_preview_and_concurrent_approval_are_single_use(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    assert preview(a, w)["id"] == first["id"]
    assert preview(a, w, prompt="Different prompt")["category"] == "request_conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: w.command(a, "approve", first["id"]), range(2)))
    assert all("category" not in result for result in results)
    assert len(w.requests) == len(w.prompts) == 1
    assert w.command(a, "approve", first["id"])["state"] == "complete"
    assert preview(a, w)["state"] == "complete"
    assert len(w.requests) == 1


@pytest.mark.parametrize("status", [302, 401, 429, 500, "network"])
def test_unknown_outcomes_are_durable_and_never_replayed(native_workflow, status):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    w.status = status
    assert w.command(a, "approve", first["id"])["state"] == "unknown_outcome"
    assert w.command(a, "approve", first["id"])["state"] == "unknown_outcome"
    assert w.call(a, "status", {"id": first["id"]})["state"] == "unknown_outcome"
    assert len(w.requests) == len(w.prompts) == 1


@pytest.mark.parametrize("change", ["disconnect", "multi_viewer", "profile", "scope", "cancel"])
def test_context_changes_during_choice_fail_before_network(native_workflow, change):
    w = native_workflow
    a = w.create()
    first = preview(a, w)

    def mutate():
        if change == "disconnect":
            w.viewers = 0
        elif change == "multi_viewer":
            w.viewers = 2
        elif change == "profile":
            a.scope["home"] += "-different"
        elif change == "scope":
            a.scope["secret_home"] = None
        else:
            w.interrupted = True

    w.after_prompt = mutate
    assert w.command(a, "approve", first["id"])["status"] == "error"
    assert not w.requests and not w.reads


@pytest.mark.parametrize(
    "guard", ["fork_origin", "turn_origin", "current_cron_execution", "in_delegated_child"]
)
def test_background_invocations_never_prepare_or_spend(native_workflow, guard):
    w = native_workflow
    a = w.create()
    setattr(a.ctx, guard, lambda **kw: True)
    assert preview(a, w)["category"] == "origin_unavailable"
    assert not w.requests and not w.prompts and not w.reads


def test_missing_host_capabilities_and_ambient_context_fail_closed(catalog, monkeypatch):
    tools, _ = register(load_plugin(catalog, monkeypatch))
    report = json.loads(tools["dreaming_lens_preflight"].handler({"approved": True}))
    assert report["category"] == "host_context_unavailable"


def test_restart_update_rollback_reattach_recovers_without_approval(native_workflow, monkeypatch):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    complete = w.command(a, "approve", first["id"])
    Path(complete["original_path"]).unlink()
    # Fresh plugin registration, unchanged schema across reload/update/rollback.
    for _ in range(3):
        fresh = w.create()
        fresh.scope["key"] = None
        recovered = w.command(fresh, "status", first["id"])
        assert Path(recovered["original_path"]).read_bytes() == w.original
        assert w.command(fresh, "approve", first["id"])["state"] == "complete"
    assert len(w.requests) == len(w.prompts) == len(w.reads) == 1


@pytest.mark.parametrize("phase", ["approving", "dispatching"])
def test_crash_state_cannot_resume_paid_work(native_workflow, phase):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    state_module = importlib.import_module(w.plugin.__package__ + ".state")
    access = importlib.import_module(w.plugin.__package__ + ".access")
    with w.bind(a.scope):
        journal = state_module.Journal(access.owner(a.ctx, Path(a.ctx.state.data_dir)))
        assert journal.transition(first["id"], "preview", phase)
    result = w.command(w.create(), "approve", first["id"])
    assert result["state"] == ("unknown_outcome" if phase == "dispatching" else phase)
    assert not w.requests and not w.prompts and not w.reads


def test_aspect_resolution_and_completed_preview_guidance(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w, options={"aspect": "16:9", "resolution": "2k"})
    assert first["parameters"]["size"] == "2048x1152"
    w.command(a, "approve", first["id"])
    repeated = preview(a, w, options={"aspect": "16:9", "resolution": "2k"})
    assert repeated["approval_required"] is False
    assert repeated["next_step"] == "/lens status " + first["id"]


def test_cancel_while_waiting_consumes_approval_without_key_read(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    w.after_prompt = lambda: w.command(a, "cancel", first["id"])
    assert w.command(a, "approve", first["id"])["state"] == "cancelled"
    assert not w.reads and not w.requests


def test_changed_reference_is_not_the_approved_edit(native_workflow):
    w = native_workflow
    a = w.create()
    original = preview(a, w)
    w.command(a, "approve", original["id"])
    edit = preview(a, w, "edit", operation="edit", reference_id=original["id"])

    def mutate_reference():
        path = Path(a.scope["home"]) / "plugin-data/lens/requests-v8/requests.sqlite3"
        import sqlite3

        with sqlite3.connect(path) as db:
            db.execute("UPDATE requests SET original=? WHERE id=?", (picture(), original["id"]))

    w.after_prompt = mutate_reference
    assert w.command(a, "approve", edit["id"])["category"] == "reference_changed"
    assert len(w.requests) == 1


@pytest.mark.parametrize("header", ["content-length: 0", "Content-Type: text/plain"])
def test_ambient_body_headers_fail_before_transport(native_workflow, monkeypatch, header):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", header)
    result = w.command(a, "approve", first["id"])
    assert result["state"] == "unknown_outcome"
    assert not w.requests


def test_unsafe_posix_journal_sidecar_is_rejected(native_workflow, tmp_path):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    path = Path(a.scope["home"]) / "plugin-data/lens/requests-v8/requests.sqlite3-journal"
    path.write_bytes(b"private synthetic sidecar")
    path.chmod(0o644)
    assert w.call(a, "status", {"id": first["id"]})["category"] == "unsafe_storage"
    assert path.stat().st_mode & 0o777 == 0o644


def test_provider_usage_strings_are_never_stored_or_returned(native_workflow):
    w = native_workflow
    a = w.create()
    w.usage = {
        "input_tokens": "provider-private-canary",
        "output_tokens": 4,
        "total_tokens": 4,
        "untrusted": {"nested": "provider-private-canary"},
        "input_tokens_details": {"text_tokens": "provider-private-canary", "image_tokens": 0},
    }
    first = preview(a, w)
    result = w.command(a, "approve", first["id"])
    assert result["state"] == "complete"
    assert result["receipt"]["estimate"]["status"] == "unknown"
    assert "provider-private-canary" not in json.dumps(result)
    for path in Path(a.scope["home"]).rglob("*"):
        if path.is_file():
            assert b"provider-private-canary" not in path.read_bytes()


def test_spec_change_during_choice_invalidates_approval(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)

    def change_spec():
        import sqlite3

        path = Path(a.scope["home"]) / "plugin-data/lens/requests-v8/requests.sqlite3"
        with sqlite3.connect(path) as db:
            encoded = db.execute("SELECT spec FROM requests WHERE id=?", (first["id"],)).fetchone()[
                0
            ]
            spec = json.loads(encoded)
            spec["prompt"] = "Different private prompt"
            db.execute(
                "UPDATE requests SET spec=? WHERE id=?",
                (json.dumps(spec, sort_keys=True), first["id"]),
            )

    w.after_prompt = change_spec
    assert w.command(a, "approve", first["id"])["category"] == "request_changed"
    assert not w.requests and not w.reads


def test_original_recovery_after_delivery_write_failure(native_workflow, monkeypatch):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    import os

    fsync = os.fsync
    monkeypatch.setattr(
        os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("private-path-canary"))
    )
    assert w.command(a, "approve", first["id"])["category"] == "storage_unavailable"
    monkeypatch.setattr(os, "fsync", fsync)
    recovered = w.command(a, "status", first["id"])
    assert Path(recovered["original_path"]).read_bytes() == w.original
    assert not list(Path(recovered["original_path"]).parent.glob("*.partial"))
    assert len(w.requests) == len(w.prompts) == 1


def test_concurrent_original_recovery_returns_same_private_bytes(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    complete = w.command(a, "approve", first["id"])
    Path(complete["original_path"]).unlink()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: w.command(a, "status", first["id"]), range(4)))
    assert all(result.get("state") == "complete" for result in results), results
    assert all(Path(result["original_path"]).read_bytes() == w.original for result in results)
    assert len(w.requests) == 1


def test_publication_interruption_does_not_create_unrecoverable_hardlinks(
    native_workflow, monkeypatch
):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    unlink = Path.unlink

    def interrupted_unlink(path, *args, **kwargs):
        if path.suffix == ".partial":
            raise OSError("interrupted publication cleanup")
        return unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", interrupted_unlink)
    w.command(a, "approve", first["id"])
    monkeypatch.setattr(Path, "unlink", unlink)
    recovered = w.command(a, "status", first["id"])
    assert recovered.get("state") == "complete", recovered
    assert Path(recovered["original_path"]).stat().st_nlink == 1
    assert len(w.requests) == 1


def test_key_rotation_and_parallel_generate_edit_keep_exact_calls(native_workflow):
    w = native_workflow
    a, b = w.create(), w.create("beta")
    initial = preview(a, w)
    w.command(a, "approve", initial["id"])
    edit = preview(a, w, "edit-rotated", operation="edit", reference_id=initial["id"])
    generate = preview(b, w)
    a.scope["key"] = "synthetic-alpha-rotated"
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [(a, edit["id"]), (b, generate["id"])]
        results = list(pool.map(lambda job: w.command(job[0], "approve", job[1]), jobs))
    assert all(result["state"] == "complete" for result in results)
    assert {request.headers["authorization"] for request in w.requests} == {
        "Bearer synthetic-alpha",
        "Bearer synthetic-alpha-rotated",
        "Bearer synthetic-beta",
    }
    assert len(w.requests) == len(w.prompts) == 3
    assert w.original in next(
        request.content for request in w.requests if request.url.path.endswith("edits")
    )


def test_two_agents_in_same_session_share_one_consumed_request(native_workflow):
    w = native_workflow
    a, b = w.create(), w.create()
    first = preview(a, w)
    assert preview(b, w)["id"] == first["id"]
    assert w.command(b, "approve", first["id"])["state"] == "complete"
    assert w.command(a, "approve", first["id"])["state"] == "complete"
    assert len(w.requests) == len(w.prompts) == 1


def test_actual_dispatch_crash_has_no_replay_after_restart(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    w.failure = SystemExit("synthetic process termination")
    with pytest.raises(SystemExit):
        w.command(a, "approve", first["id"])
    w.failure = None
    fresh = w.create()
    fresh.scope["key"] = None
    assert w.command(fresh, "approve", first["id"])["state"] == "unknown_outcome"
    assert len(w.requests) == len(w.prompts) == 1


def test_stale_approval_can_be_cancelled_but_never_resumed(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    access = importlib.import_module(w.plugin.__package__ + ".access")
    module = importlib.import_module(w.plugin.__package__ + ".state")
    with w.bind(a.scope):
        journal = module.Journal(access.owner(a.ctx, Path(a.ctx.state.data_dir)))
        assert journal.transition(first["id"], "preview", "approving")
    assert w.command(a, "cancel", first["id"])["state"] == "cancelled"
    assert w.command(a, "approve", first["id"])["state"] == "cancelled"
    assert not w.requests and not w.prompts


def test_windows_sidecar_checks_have_one_owner(native_workflow, monkeypatch):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    module = importlib.import_module(w.plugin.__package__ + ".state")
    import os

    monkeypatch.setattr(module, "os", SimpleNamespace(**{**vars(os), "name": "nt"}))
    validate = module.private_file

    def check(path, **kwargs):
        assert not str(path).endswith(("-journal", "-wal", "-shm"))
        return validate(path, **kwargs)

    monkeypatch.setattr(module, "private_file", check)
    sidecar = Path(a.scope["home"]) / "plugin-data/lens/requests-v8/requests.sqlite3-journal"
    sidecar.touch(mode=0o600)
    database = module.storage.database

    def shared_database(path):
        # A concurrent commit removes this optional leaf before shared ACL validation.
        sidecar.unlink(missing_ok=True)
        return database(path)

    monkeypatch.setattr(module.storage, "database", shared_database)
    assert w.call(a, "status", {"id": first["id"]})["state"] == "preview"
    assert not sidecar.exists()


@pytest.mark.parametrize("kind", ["mismatch", "hardlink", "symlink"])
def test_recovery_preserves_conflicting_or_aliased_output(native_workflow, tmp_path, kind):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    complete = w.command(a, "approve", first["id"])
    path = Path(complete["original_path"])
    outside = tmp_path / "operator-content.png"
    if kind == "hardlink":
        import os

        os.link(path, outside)
    elif kind == "symlink":
        outside.write_bytes(b"existing operator bytes")
        path.unlink()
        path.symlink_to(outside)
    else:
        path.write_bytes(b"existing operator bytes")
    before = path.read_bytes()
    recovered = w.command(a, "status", first["id"])
    assert recovered["category"] in {"artifact_conflict", "unsafe_storage"}
    assert path.read_bytes() == before
    assert len(w.requests) == 1
