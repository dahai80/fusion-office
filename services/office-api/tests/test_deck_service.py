# DeckCompilerService tests: compile/manifest/patch lifecycle with revision
# locking and on-disk deck store (spec sections two + four).

import json
import re
from urllib.parse import parse_qs, urlsplit

import threading

import pytest

from office_api.artifact_blobs import ArtifactAccessError, ArtifactIntegrityError, signed_artifact_query, verify_signed_query
from office_api.deck_ast import DeckNotFoundError, RevisionMismatchError, SlideNotFoundError
from office_api.deck_service import DeckCompilerService
from office_api.identity import CallerContext, DeckAccessError


def _matrix_slide(sid: str = "s1") -> dict:
    return {
        "slide_id": sid, "layout": "comparison_matrix",
        "title": "自改进范式正从数据自举转向架构级自修改",
        "citations": [{"ref_id": "R1", "label": "STaR 2022"}],
        "body": {
            "kind": "comparison_matrix",
            "columns": [{"key": "m", "header": "代表工作"}, {"key": "v", "header": "验证", "highlight": True}],
            "rows": [{"m": "STaR", "v": "过滤"}, {"m": "SRM", "v": "judge"}],
        },
    }


def _deck(slides: list[dict]) -> dict:
    return {
        "schema_version": "1.0",
        "meta": {"title": "RSI 洞察报告", "language": "zh-CN"},
        "theme": {"theme_id": "tech_dark"},
        "slides": slides,
    }


def _caller() -> CallerContext:
    return CallerContext(tenant_id="tenant-a", owner_id="user-a")


def _source_file(svc, deck_id: str, tmp_path, name: str = "source.bin"):
    source = tmp_path / name
    source.write_bytes(svc.read_artifact(deck_id, 1, _caller()))
    return source


@pytest.fixture()
def svc(tmp_path):
    return DeckCompilerService(workspace_dir=tmp_path)


@pytest.fixture(autouse=True)
def identity_key(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", "test-secret-32-byte-minimum-value")


def test_compile_returns_manifest_and_artifact(svc) -> None:
    resp = svc.compile_deck(_deck([_matrix_slide()]), strict_mode=False, caller=_caller())
    assert resp["status"] == "compiled"
    assert resp["revision"] == 1
    assert resp["deck_id"].startswith("dk_")
    assert resp["artifact"]["size_bytes"] > 0
    assert resp["artifact"]["pptx_uri"] == f"/v1/decks/{resp['deck_id']}/artifact"
    assert re.fullmatch(r"[a-f0-9]{32}", resp["artifact"]["pptx_artifact_id"])
    assert resp["artifact"]["pptx_url"].startswith(f"/v1/artifacts/{resp['artifact']['pptx_artifact_id']}?")
    assert str(svc.workspace) not in resp["artifact"]["pptx_url"]
    state = svc.load_state(resp["deck_id"])
    assert state["artifacts"][resp["artifact"]["pptx_artifact_id"]]["kind"] == "pptx"
    assert resp["slide_manifest"][0]["slide_id"] == "s1"
    assert resp["slide_manifest"][0]["content_hash"]
    assert resp["metrics"]["slide_count"] == 1
    assert resp["metrics"]["error_count"] == 0


def test_compile_diagnostics_on_unsized_matrix(svc) -> None:
    d = _deck([_matrix_slide()])
    d["slides"][0].pop("citations")
    resp = svc.compile_deck(d, strict_mode=False, caller=_caller())
    assert resp["status"] == "compiled_with_warnings"
    assert any(x["code"] == "W_MISSING_CITATION" for x in resp["diagnostics"])
    assert resp["metrics"]["warning_count"] >= 1


def test_patch_replace_bumps_revision(svc) -> None:
    resp = svc.compile_deck(_deck([_matrix_slide("s1"), _matrix_slide("s2")]), caller=_caller())
    deck_id = resp["deck_id"]
    new_slide = _matrix_slide("s1")
    new_slide["title"] = "改后的标题也保持结论式"
    out = svc.patch_slide(deck_id, expected_revision=1, operations=[
        {"op": "replace_slide", "slide_id": "s1", "slide": new_slide},
    ], caller=_caller())
    assert out["new_revision"] == 2
    assert out["affected_slide_ids"] == ["s1"]
    manifest = svc.get_manifest(deck_id, _caller())
    assert manifest["latest_revision"] == 2


def test_patch_stale_revision_conflicts(svc) -> None:
    resp = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = resp["deck_id"]
    with pytest.raises(RevisionMismatchError) as exc:
        svc.patch_slide(deck_id, expected_revision=99, operations=[
            {"op": "replace_slide", "slide_id": "s1", "slide": _matrix_slide()},
        ], caller=_caller())
    assert exc.value.latest_revision == 1


def test_patch_unknown_slide_and_ops(svc) -> None:
    resp = svc.compile_deck(_deck([_matrix_slide("s1"), _matrix_slide("s2")]), caller=_caller())
    deck_id = resp["deck_id"]
    with pytest.raises(SlideNotFoundError):
        svc.patch_slide(deck_id, expected_revision=1, operations=[
            {"op": "delete_slide", "slide_id": "nope"},
        ], caller=_caller())
    out = svc.patch_slide(deck_id, expected_revision=1, operations=[
        {"op": "delete_slide", "slide_id": "s2"},
        {"op": "insert_after", "target_slide_id": "s1", "slide": _matrix_slide("s3")},
    ], caller=_caller())
    assert out["new_revision"] == 2
    ids = [m["slide_id"] for m in svc.get_manifest(deck_id, _caller())["slides"]]
    assert ids == ["s1", "s3"]


def test_workspace_permissions_are_private(tmp_path) -> None:
    import os
    import stat
    ws = tmp_path / "decks"
    ws.mkdir(mode=0o755)
    ws.chmod(0o755)
    svc = DeckCompilerService(workspace_dir=ws)
    mode = stat.S_IMODE(os.stat(ws).st_mode)
    assert mode == 0o700, f"workspace mode {oct(mode)} != 0o700"


def test_deck_dir_and_artifact_permissions(tmp_path) -> None:
    import os
    import stat
    svc = DeckCompilerService(workspace_dir=tmp_path)
    resp = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = resp["deck_id"]
    # Issue #141: new decks persist in the SQLite store + content-addressed
    # blobs; no per-deck directory or state.json is created anymore.
    assert not (tmp_path / deck_id).exists()
    blob = tmp_path / "blobs" / resp["artifact"]["sha256"][:2] / resp["artifact"]["sha256"]
    blob_mode = stat.S_IMODE(os.stat(blob).st_mode)
    assert blob_mode == 0o600, f"blob mode {oct(blob_mode)} != 0o600"
    ws_mode = stat.S_IMODE(os.stat(tmp_path).st_mode)
    assert ws_mode == 0o700, f"workspace mode {oct(ws_mode)} != 0o700"


def test_pptx_uri_is_not_a_local_path(svc) -> None:
    resp = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    uri = resp["artifact"]["pptx_uri"]
    assert uri.startswith("/v1/decks/"), "pptx_uri must be a resource URL, not a filesystem path"
    assert uri.endswith("/artifact"), "pptx_uri must point to the artifact endpoint"


def test_patch_registers_new_blob_and_keeps_revision_binding(svc) -> None:
    created = svc.compile_deck(_deck([_matrix_slide("s1"), _matrix_slide("s2")]), caller=_caller())
    patched = svc.patch_slide(created["deck_id"], 1, [{"op": "delete_slide", "slide_id": "s2"}], _caller())
    artifact = patched["artifact"]
    assert re.fullmatch(r"[a-f0-9]{32}", artifact["pptx_artifact_id"])
    assert artifact["pptx_artifact_id"] != created["artifact"]["pptx_artifact_id"]
    descriptor, data = svc.read_blob(artifact["pptx_artifact_id"], "tenant-a", _caller())
    assert descriptor["revision"] == 2
    assert descriptor["kind"] == "pptx"
    assert data.startswith(b"PK")


def test_artifact_url_is_tenant_scoped(svc) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    artifact_id = created["artifact"]["pptx_artifact_id"]
    with pytest.raises(ArtifactAccessError):
        svc.read_blob(artifact_id, "tenant-b")
    with pytest.raises(DeckNotFoundError):
        svc.read_blob("f" * 32, "tenant-a")


def test_artifact_detects_storage_digest_mismatch(svc) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    artifact_id = created["artifact"]["pptx_artifact_id"]
    descriptor = svc.load_state(created["deck_id"])["artifacts"][artifact_id]
    blob = svc.workspace / "blobs" / descriptor["content_ref"][:2] / descriptor["content_ref"]
    blob.write_bytes(b"tampered")
    with pytest.raises(ArtifactIntegrityError, match="storage digest mismatch"):
        svc.read_blob(artifact_id, "tenant-a")


def test_artifact_credentials_expire(svc) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    artifact_id = created["artifact"]["pptx_artifact_id"]
    query = signed_artifact_query(artifact_id, "tenant-a", expires=1)
    with pytest.raises(ArtifactAccessError, match="expired"):
        verify_signed_query(artifact_id, query["tenant_id"], int(query["expires"]), query["signature"])


def test_caller_must_match_signed_tenant_and_deck_acl(svc) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    artifact_id = created["artifact"]["pptx_artifact_id"]
    with pytest.raises(ArtifactAccessError, match="caller tenant"):
        svc.read_blob(artifact_id, "tenant-a", CallerContext("tenant-b", "user-a"))
    with pytest.raises(DeckAccessError, match="forbidden"):
        svc.read_blob(artifact_id, "tenant-a", CallerContext("tenant-a", "user-b"))
    admin = CallerContext("tenant-a", "admin", "admin")
    descriptor, _ = svc.read_blob(artifact_id, "tenant-a", admin)
    assert descriptor["owner_id"] == "user-a"


def test_concurrent_artifact_registration_preserves_every_descriptor(svc, tmp_path, monkeypatch) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    source = _source_file(svc, deck_id, tmp_path)
    barrier = threading.Barrier(2)
    save_state = svc._save_state

    def synchronized_save(requested_deck_id, state):
        try:
            barrier.wait(timeout=1)
        except threading.BrokenBarrierError:
            pass
        save_state(requested_deck_id, state)

    monkeypatch.setattr(svc, "_save_state", synchronized_save)
    descriptors = []
    def register():
        descriptors.append(svc.register_artifact(deck_id, 1, "png", source, "tenant-a", "user-a"))

    threads = [threading.Thread(target=register) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert not any(thread.is_alive() for thread in threads)
    state = svc.load_state(deck_id)
    assert {descriptor["artifact_id"] for descriptor in descriptors} <= set(state["artifacts"])


def test_read_blob_waits_for_same_deck_state_write(svc, tmp_path, monkeypatch) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    artifact_id = created["artifact"]["pptx_artifact_id"]
    source = _source_file(svc, deck_id, tmp_path)
    # Issue #141: the store is transactional, so a reader during a paused
    # registration sees the last committed state — never a partial write.
    save_started = threading.Event()
    finish_write = threading.Event()
    save_state = svc._save_state

    def paused_save(requested_deck_id, state):
        save_started.set()
        if not finish_write.wait(timeout=5):
            raise TimeoutError("test did not release state writer")
        save_state(requested_deck_id, state)

    monkeypatch.setattr(svc, "_save_state", paused_save)
    registration_error = []
    read_result = []

    def register():
        try:
            svc.register_artifact(deck_id, 1, "png", source, "tenant-a", "user-a")
        except Exception as error:
            registration_error.append(error)

    writer = threading.Thread(target=register)
    writer.start()
    assert save_started.wait(timeout=5)
    reader = threading.Thread(target=lambda: read_result.append(svc.read_blob(artifact_id, "tenant-a")))
    reader.start()
    finish_write.set()
    writer.join(timeout=10)
    reader.join(timeout=10)
    assert not writer.is_alive()
    assert not reader.is_alive()
    assert not registration_error
    assert read_result[0][0]["artifact_id"] == artifact_id


def test_cold_index_read_waits_for_same_deck_state_write(tmp_path, monkeypatch) -> None:
    first = DeckCompilerService(workspace_dir=tmp_path)
    created = first.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    artifact_id = created["artifact"]["pptx_artifact_id"]
    source = tmp_path / "preview-source.png"
    source.write_bytes(first.read_artifact(deck_id, 1, _caller()))
    restarted = DeckCompilerService(workspace_dir=tmp_path)
    save_started = threading.Event()
    finish_write = threading.Event()
    save_state = restarted._save_state

    def paused_save(requested_deck_id, state):
        save_started.set()
        if not finish_write.wait(timeout=5):
            raise TimeoutError("test did not release state writer")
        save_state(requested_deck_id, state)

    monkeypatch.setattr(restarted, "_save_state", paused_save)
    registration_error = []
    read_result = []

    def register():
        try:
            restarted.register_artifact(deck_id, 1, "png", source, "tenant-a", "user-a")
        except Exception as error:
            registration_error.append(error)

    writer = threading.Thread(target=register)
    writer.start()
    assert save_started.wait(timeout=5)
    reader = threading.Thread(target=lambda: read_result.append(restarted.read_blob(artifact_id, "tenant-a")))
    reader.start()
    finish_write.set()
    writer.join(timeout=10)
    reader.join(timeout=10)
    assert not writer.is_alive()
    assert not reader.is_alive()
    assert not registration_error
    assert read_result[0][0]["artifact_id"] == artifact_id


def test_cold_index_merges_concurrent_registration_without_rescanning(tmp_path, monkeypatch) -> None:
    first = DeckCompilerService(workspace_dir=tmp_path)
    deck_a = first.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_b = first.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    restarted = DeckCompilerService(workspace_dir=tmp_path)
    first_deck_read = threading.Event()
    finish_first_read = threading.Event()
    read_deck_state = restarted._read_deck_state
    scanned_decks = []

    def paused_read(deck_id):
        state = read_deck_state(deck_id)
        if not restarted._artifact_index_complete:
            scanned_decks.append(deck_id)
        if deck_id == deck_a["deck_id"] and not first_deck_read.is_set():
            first_deck_read.set()
            if not finish_first_read.wait(timeout=5):
                raise TimeoutError("test did not release cold index scan")
        return state

    monkeypatch.setattr(restarted, "_read_deck_state", paused_read)
    read_result = []
    reader = threading.Thread(target=lambda: read_result.append(restarted.read_blob(deck_a["artifact"]["pptx_artifact_id"], "tenant-a")))
    reader.start()
    assert first_deck_read.wait(timeout=5)
    source = tmp_path / "deck-b-source.png"
    source.write_bytes(first.read_artifact(deck_b["deck_id"], 1, _caller()))
    registered = restarted.register_artifact(deck_b["deck_id"], 1, "png", source, "tenant-a", "user-a")
    finish_first_read.set()
    reader.join(timeout=10)
    assert not reader.is_alive()
    assert read_result[0][0]["artifact_id"] == deck_a["artifact"]["pptx_artifact_id"]
    assert restarted.read_blob(registered["artifact_id"], "tenant-a")[0]["artifact_id"] == registered["artifact_id"]
    assert sorted(scanned_decks) == sorted([deck_a["deck_id"], deck_b["deck_id"]])


def test_cold_index_builder_failure_wakes_waiter_for_retry(tmp_path, monkeypatch) -> None:
    created = DeckCompilerService(workspace_dir=tmp_path).compile_deck(_deck([_matrix_slide()]), caller=_caller())
    artifact_id = created["artifact"]["pptx_artifact_id"]
    restarted = DeckCompilerService(workspace_dir=tmp_path)
    original_deck_ids = restarted.store.deck_ids
    fail_scan = threading.Event()
    release_scan = threading.Event()
    scan_calls = 0

    def controlled_deck_ids():
        nonlocal scan_calls
        scan_calls += 1
        if scan_calls == 1:
            fail_scan.set()
            if not release_scan.wait(timeout=5):
                raise TimeoutError("test did not release failed cold index scan")
            raise RuntimeError("injected index failure")
        return original_deck_ids()

    monkeypatch.setattr(restarted.store, "deck_ids", controlled_deck_ids)
    results = []
    errors = []

    def read_artifact():
        try:
            results.append(restarted.read_blob(artifact_id, "tenant-a"))
        except Exception as error:
            errors.append(error)

    failing_reader = threading.Thread(target=read_artifact)
    failing_reader.start()
    assert fail_scan.wait(timeout=5)
    waiting_reader = threading.Thread(target=read_artifact)
    waiting_reader.start()
    release_scan.set()
    failing_reader.join(timeout=10)
    waiting_reader.join(timeout=10)
    assert not failing_reader.is_alive()
    assert not waiting_reader.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], RuntimeError)
    assert len(results) == 1
    assert results[0][0]["artifact_id"] == artifact_id


def test_new_service_instance_reads_existing_artifact(tmp_path) -> None:
    first = DeckCompilerService(workspace_dir=tmp_path)
    created = first.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    restarted = DeckCompilerService(workspace_dir=tmp_path)
    descriptor, data = restarted.read_blob(created["artifact"]["pptx_artifact_id"], "tenant-a")
    assert descriptor["deck_id"] == created["deck_id"]
    assert data.startswith(b"PK")


def test_quarantined_artifact_is_denied_even_for_admin(svc) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    state = svc.load_state(deck_id)
    state.pop("tenant_id")
    svc.store.patch(deck_id, state["revision"], state)
    with pytest.raises(Exception) as exc:
        svc.read_blob(created["artifact"]["pptx_artifact_id"], "tenant-a", CallerContext("tenant-a", "admin", "admin"))
    assert getattr(exc.value, "code", None) == "E_DECK_QUARANTINED"


def test_revision_ten_retains_newest_numeric_revisions(svc) -> None:
    created = svc.compile_deck(_deck([_matrix_slide("s1"), _matrix_slide("s2")]), caller=_caller())
    deck_id = created["deck_id"]
    artifact = created["artifact"]
    for revision in range(1, 10):
        artifact = svc.patch_slide(deck_id, revision, [{"op": "replace_slide", "slide_id": "s1", "slide": _matrix_slide("s1")}], _caller())["artifact"]
    state = svc._load_state(deck_id)
    assert state["revision"] == 10
    assert artifact["pptx_artifact_id"] in state["artifacts"]
    descriptor, data = svc.read_blob(artifact["pptx_artifact_id"], "tenant-a")
    assert descriptor["revision"] == 10
    assert data.startswith(b"PK")
    revisions = sorted(descriptor["revision"] for descriptor in state["artifacts"].values() if descriptor["kind"] == "pptx")
    assert revisions == list(range(1, 11))


def test_cached_artifact_registration_reuses_matching_descriptor(svc, tmp_path) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    source = _source_file(svc, deck_id, tmp_path)
    first = svc.register_artifact(deck_id, 1, "png", source, "tenant-a", "user-a", dpi=96, page_index=1)
    second = svc.register_artifact(deck_id, 1, "png", source, "tenant-a", "user-a", dpi=96, page_index=1)
    assert second["artifact_id"] == first["artifact_id"]
    state = svc._load_state(deck_id)
    assert list(state["artifacts"]).count(first["artifact_id"]) == 1
    assert len(state["artifacts"]) == 2


def test_lock_creation_returns_same_lock_for_concurrent_callers(svc, monkeypatch) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    svc._locks.pop(deck_id, None)
    first_constructor = threading.Event()
    second_constructor = threading.Event()
    release_first = threading.Event()
    original_lock = threading.RLock
    constructor_calls = 0

    def controlled_lock():
        nonlocal constructor_calls
        constructor_calls += 1
        if constructor_calls == 1:
            first_constructor.set()
            if not release_first.wait(timeout=5):
                raise TimeoutError("first lock constructor was not released")
        else:
            second_constructor.set()
        return original_lock()

    monkeypatch.setattr(threading, "RLock", controlled_lock)
    locks = []
    errors = []

    def get_lock():
        try:
            locks.append(svc._lock_for(deck_id))
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=get_lock) for _ in range(2)]
    threads[0].start()
    assert first_constructor.wait(timeout=5)
    threads[1].start()
    concurrent_constructor = second_constructor.wait(timeout=0.1)
    release_first.set()
    for thread in threads:
        thread.join(timeout=10)
    assert not any(thread.is_alive() for thread in threads)
    assert not errors
    assert len(locks) == 2
    assert locks[0] is locks[1]
    assert concurrent_constructor is False


def test_patch_persists_revision_and_descriptor_in_one_state_commit(svc, monkeypatch) -> None:
    created = svc.compile_deck(_deck([_matrix_slide("s1"), _matrix_slide("s2")]), caller=_caller())
    saves = []
    store_patch = svc.store.patch

    def capture_patch(deck_id, expected_revision, state):
        saves.append((expected_revision, json.loads(json.dumps(state))))
        store_patch(deck_id, expected_revision, state)

    monkeypatch.setattr(svc.store, "patch", capture_patch)
    patched = svc.patch_slide(created["deck_id"], 1, [{"op": "delete_slide", "slide_id": "s2"}], _caller())
    artifact_id = patched["artifact"]["pptx_artifact_id"]
    assert len(saves) == 1
    assert saves[0][0] == 1
    assert saves[0][1]["revision"] == 2
    assert saves[0][1]["artifacts"][artifact_id]["revision"] == 2


def test_artifact_url_encodes_signed_tenant(svc) -> None:
    tenant = "tenant-a&role=admin#fragment"
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=CallerContext(tenant, "user-a"))
    url = created["artifact"]["pptx_url"]
    query = parse_qs(urlsplit(url).query)
    assert query["tenant_id"] == [tenant]
    assert query.keys() == {"tenant_id", "expires", "signature"}
    assert "#" not in url


def test_unknown_artifact_lookup_does_not_scan_deck_states(svc, monkeypatch) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    artifact_id = created["artifact"]["pptx_artifact_id"]
    original_read_text = svc._load_state(created["deck_id"])
    state_path = svc.workspace / created["deck_id"] / "state.json"
    original_reader = type(state_path).read_text

    def fail_read(path, *args, **kwargs):
        if path == state_path:
            raise AssertionError("artifact lookup scanned an unrelated deck state")
        return original_reader(path, *args, **kwargs)

    assert original_read_text["deck_id"] == created["deck_id"]
    with pytest.raises(DeckNotFoundError):
        svc.read_blob("f" * 32, "tenant-a")
    monkeypatch.setattr(type(state_path), "read_text", fail_read)
    with pytest.raises(DeckNotFoundError):
        svc.read_blob("e" * 32, "tenant-a")
