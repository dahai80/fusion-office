# Issue #141: SQLite WAL deck store — DeckRecord single source of truth,
# expected_revision CAS at the store layer, revision TTL (default 10),
# content-addressed artifact blobs, and legacy state.json import.

import json
import sqlite3
import threading

import pytest

from office_api.deck_ast import DeckNotFoundError, RevisionMismatchError
from office_api.deck_service import DeckCompilerService
from office_api.deck_store import DeckStore
from office_api.identity import CallerContext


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


def _caller(tenant: str = "tenant-a", owner: str = "user-a") -> CallerContext:
    return CallerContext(tenant_id=tenant, owner_id=owner)


@pytest.fixture()
def svc(tmp_path):
    return DeckCompilerService(workspace_dir=tmp_path)


@pytest.fixture(autouse=True)
def identity_key(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", "test-secret-32-byte-minimum-value")


def test_store_uses_wal_journal_mode(tmp_path) -> None:
    store = DeckStore(tmp_path)
    conn = sqlite3.connect(store.db_path)
    try:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    finally:
        conn.close()
    assert mode == "wal"


def test_store_create_and_get_roundtrip(tmp_path) -> None:
    store = DeckStore(tmp_path)
    state = {"deck_id": "dk_aaaaaaaaaa", "tenant_id": "t", "owner_id": "u", "revision": 1, "ast": {"slides": []}}
    store.create("dk_aaaaaaaaaa", state)
    loaded = store.get("dk_aaaaaaaaaa")
    assert loaded["revision"] == 1
    assert loaded["tenant_id"] == "t"
    with pytest.raises(DeckNotFoundError):
        store.get("dk_zzzzzzzzzz")


def test_store_patch_cas_success_and_stale(tmp_path) -> None:
    store = DeckStore(tmp_path)
    state = {"deck_id": "dk_aaaaaaaaaa", "tenant_id": "t", "owner_id": "u", "revision": 1, "ast": {"slides": []}}
    store.create("dk_aaaaaaaaaa", state)
    state["revision"] = 2
    store.patch("dk_aaaaaaaaaa", 1, state)
    assert store.get("dk_aaaaaaaaaa")["revision"] == 2
    with pytest.raises(RevisionMismatchError) as exc:
        store.patch("dk_aaaaaaaaaa", 1, state)
    assert exc.value.latest_revision == 2
    assert store.get("dk_aaaaaaaaaa")["revision"] == 2


def test_patch_via_second_service_instance_sees_committed_revision(svc, tmp_path) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    other = DeckCompilerService(workspace_dir=tmp_path)
    other_state = other.load_state(deck_id)
    assert other_state["revision"] == 1
    ops = [{"op": "replace_slide", "slide_id": "s1", "slide": _matrix_slide("s1")}]
    resp = other.patch_slide(deck_id, 1, ops, _caller())
    assert resp["new_revision"] == 2
    with pytest.raises(RevisionMismatchError):
        svc.patch_slide(deck_id, 1, ops, _caller())


def test_concurrent_patches_across_instances_lose_no_updates(svc, tmp_path) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    others = [DeckCompilerService(workspace_dir=tmp_path) for _ in range(3)]
    results: list[tuple[int, int]] = []
    lock = threading.Lock()

    def patch_from(instance: DeckCompilerService, expected: int) -> None:
        ops = [{"op": "replace_slide", "slide_id": "s1", "slide": _matrix_slide("s1")}]
        try:
            resp = instance.patch_slide(deck_id, expected, ops, _caller())
            with lock:
                results.append((expected, resp["new_revision"]))
        except RevisionMismatchError:
            with lock:
                results.append((expected, -1))

    for expected in (1, 2):
        threads = [
            threading.Thread(target=patch_from, args=(others[i % 3], expected))
            for i in range(6)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    wins = [r for r in results if r[1] != -1]
    assert len(wins) == 2
    assert wins[0] == (1, 2) and wins[1] == (2, 3)
    final = svc.load_state(deck_id)
    assert final["revision"] == 3
    assert len(final["artifacts"]) >= 3


def test_revision_ttl_default_ten_and_env_override(svc, tmp_path, monkeypatch) -> None:
    deck_id = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())["deck_id"]
    ops = [{"op": "replace_slide", "slide_id": "s1", "slide": _matrix_slide("s1")}]
    for _ in range(11):
        state = svc.load_state(deck_id)
        svc.patch_slide(deck_id, state["revision"], ops, _caller())
    final = svc.load_state(deck_id)
    assert final["revision"] == 12
    assert len(final["artifacts"]) == 10
    monkeypatch.setenv("FUSION_OFFICE_DECK_REVISION_TTL", "3")
    trimmed = DeckCompilerService(workspace_dir=tmp_path)
    state = trimmed.load_state(deck_id)
    trimmed.patch_slide(deck_id, state["revision"], ops, _caller())
    final = trimmed.load_state(deck_id)
    assert len(final["artifacts"]) == 3


def test_content_addressed_blob_and_no_state_json_for_new_decks(svc) -> None:
    created = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]
    artifact_id = created["artifact"]["pptx_artifact_id"]
    digest = created["artifact"]["sha256"]
    blob = svc.workspace / "blobs" / digest[:2] / digest
    assert blob.is_file()
    assert not (svc.workspace / deck_id / "state.json").exists()
    state = svc.load_state(deck_id)
    descriptor = state["artifacts"][artifact_id]
    assert descriptor["content_ref"] == digest
    assert "path" not in descriptor
    descriptor2, data = svc.read_blob(artifact_id, "tenant-a")
    assert descriptor2["sha256"] == digest
    assert len(data) == created["artifact"]["size_bytes"]


def test_prune_releases_unreferenced_blobs(svc) -> None:
    deck_id = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())["deck_id"]
    ops: list[dict] = []
    seen: list[str] = []
    for i in range(4):
        slide = _matrix_slide("s1")
        slide["citations"].append({"ref_id": f"R{i}", "label": f"rev {i}"})
        ops.append([{"op": "replace_slide", "slide_id": "s1", "slide": slide}])
    for i, op in enumerate(ops):
        state = svc.load_state(deck_id)
        resp = svc.patch_slide(deck_id, state["revision"], op, _caller())
        seen.append(resp["artifact"]["sha256"])
    for d in seen:
        assert (svc.workspace / "blobs" / d[:2] / d).is_file()
    for i in range(12):
        slide = _matrix_slide("s1")
        slide["citations"].append({"ref_id": f"L{i}", "label": f"late {i}"})
        state = svc.load_state(deck_id)
        svc.patch_slide(deck_id, state["revision"], [{"op": "replace_slide", "slide_id": "s1", "slide": slide}], _caller())
    current = set(svc.artifact_digests(deck_id))
    assert len(current) == 10
    removed = set(seen) - current
    assert removed
    for d in removed:
        assert not (svc.workspace / "blobs" / d[:2] / d).exists()


def test_multiprocess_patches_serialize_via_store_cas(tmp_path) -> None:
    # Issue #141 acceptance: 4 workers patching the same deck concurrently
    # must lose no update; stale expected_revision fails loud instead of
    # overwriting (WAL + BEGIN IMMEDIATE CAS across process boundaries).
    import multiprocessing

    first = DeckCompilerService(workspace_dir=tmp_path)
    created = first.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    deck_id = created["deck_id"]

    def worker(result_queue, workspace_str: str, rounds: int) -> None:
        svc = DeckCompilerService(workspace_dir=__import__("pathlib").Path(workspace_str))
        wins = 0
        stale = 0
        for _ in range(rounds):
            state = svc.load_state(deck_id)
            slide = _matrix_slide("s1")
            slide["citations"].append({"ref_id": f"R{state['revision']}", "label": f"rev {state['revision']}"})
            try:
                svc.patch_slide(deck_id, state["revision"], [{"op": "replace_slide", "slide_id": "s1", "slide": slide}], _caller())
                wins += 1
            except RevisionMismatchError:
                stale += 1
        result_queue.put((wins, stale))

    ctx = multiprocessing.get_context("fork")
    queue = ctx.Queue()
    processes = [ctx.Process(target=worker, args=(queue, str(tmp_path), 10)) for _ in range(4)]
    for p in processes:
        p.start()
    for p in processes:
        p.join(timeout=120)
        assert p.exitcode == 0
    results = [queue.get(timeout=10) for _ in range(4)]
    wins = sum(r[0] for r in results)
    stale = sum(r[1] for r in results)
    assert wins + stale == 40
    final = first.load_state(deck_id)
    assert final["revision"] == 1 + wins
    # Every winning revision left exactly one descriptor behind the TTL window.
    assert len(final["artifacts"]) == min(10, 1 + wins)
    revisions = sorted(d["revision"] for d in final["artifacts"].values())
    assert revisions == list(range(final["revision"] - len(revisions) + 1, final["revision"] + 1))


def test_legacy_state_json_deck_is_imported_and_still_readable(svc, tmp_path) -> None:
    import hashlib
    import uuid

    deck_id = "dk_deadbeef00"
    deck_dir = tmp_path / deck_id
    deck_dir.mkdir()
    pptx = svc.compile_deck(_deck([_matrix_slide()]), caller=_caller())
    data = svc.read_artifact(pptx["deck_id"], 1, _caller())
    (deck_dir / f"{deck_id}_r1.pptx").write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    artifact_id = uuid.uuid4().hex
    legacy_state = {
        "deck_id": deck_id,
        "tenant_id": "tenant-a",
        "owner_id": "user-a",
        "created_at": 1700000000,
        "acl": [],
        "meta": {"title": "legacy", "language": "zh-CN"},
        "theme": {"theme_id": "tech_dark"},
        "ast": _deck([_matrix_slide()]),
        "revision": 1,
        "slide_stats": [],
        "updated_at": 1700000000.0,
        "artifacts": {
            artifact_id: {
                "artifact_id": artifact_id,
                "deck_id": deck_id,
                "revision": 1,
                "kind": "pptx",
                "tenant_id": "tenant-a",
                "owner_id": "user-a",
                "path": f"{deck_id}/{deck_id}_r1.pptx",
                "sha256": digest,
                "size_bytes": len(data),
                "mime": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            }
        },
    }
    (deck_dir / "state.json").write_text(json.dumps(legacy_state), encoding="utf-8")
    other = DeckCompilerService(workspace_dir=tmp_path)
    state = other.load_state(deck_id)
    assert state["revision"] == 1
    descriptor, blob = other.read_blob(artifact_id, "tenant-a")
    assert blob == data
    assert "content_ref" not in descriptor
    store = other.store
    row = store.get(deck_id)
    assert row["revision"] == 1
