# DeckCompilerService tests: compile/manifest/patch lifecycle with revision
# locking and on-disk deck store (spec sections two + four).

import json
import re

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
    state = json.loads((svc.workspace / resp["deck_id"] / "state.json").read_text())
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
    deck_dir = tmp_path / deck_id
    dir_mode = stat.S_IMODE(os.stat(deck_dir).st_mode)
    assert dir_mode == 0o700, f"deck dir mode {oct(dir_mode)} != 0o700"
    state_path = deck_dir / "state.json"
    state_mode = stat.S_IMODE(os.stat(state_path).st_mode)
    assert state_mode == 0o600, f"state mode {oct(state_mode)} != 0o600"
    artifact = deck_dir / f"{deck_id}_r1.pptx"
    art_mode = stat.S_IMODE(os.stat(artifact).st_mode)
    assert art_mode == 0o600, f"artifact mode {oct(art_mode)} != 0o600"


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
    state_path = svc.workspace / created["deck_id"] / "state.json"
    descriptor = json.loads(state_path.read_text())["artifacts"][artifact_id]
    (svc.workspace / descriptor["path"]).write_bytes(b"tampered")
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


def test_concurrent_artifact_registration_preserves_every_descriptor(svc, monkeypatch) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    source = svc.workspace / deck_id / f"{deck_id}_r1.pptx"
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
    state = json.loads((svc.workspace / deck_id / "state.json").read_text())
    assert {descriptor["artifact_id"] for descriptor in descriptors} <= set(state["artifacts"])


def test_read_blob_waits_for_same_deck_state_write(svc, monkeypatch) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    artifact_id = created["artifact"]["pptx_artifact_id"]
    source = svc.workspace / deck_id / f"{deck_id}_r1.pptx"
    partial_written = threading.Event()
    finish_write = threading.Event()
    save_state = svc._save_state

    def paused_save(requested_deck_id, state):
        (svc.workspace / requested_deck_id / "state.json").write_text('{"revision":')
        partial_written.set()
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
    assert partial_written.wait(timeout=5)
    reader = threading.Thread(target=lambda: read_result.append(svc.read_blob(artifact_id, "tenant-a")))
    reader.start()
    finish_write.set()
    writer.join(timeout=10)
    reader.join(timeout=10)
    assert not writer.is_alive()
    assert not reader.is_alive()
    assert not registration_error
    assert read_result[0][0]["artifact_id"] == artifact_id


def test_quarantined_artifact_is_denied_even_for_admin(svc) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    state_path = svc.workspace / created["deck_id"] / "state.json"
    state = json.loads(state_path.read_text())
    state.pop("tenant_id")
    state_path.write_text(json.dumps(state))
    with pytest.raises(Exception) as exc:
        svc.read_blob(created["artifact"]["pptx_artifact_id"], "tenant-a", CallerContext("tenant-a", "admin", "admin"))
    assert getattr(exc.value, "code", None) == "E_DECK_QUARANTINED"
