# DeckCompilerService tests: compile/manifest/patch lifecycle with revision
# locking and on-disk deck store (spec sections two + four).

import pytest

from office_api.deck_ast import RevisionMismatchError, SlideNotFoundError
from office_api.deck_service import DeckCompilerService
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


def _caller() -> CallerContext:
    return CallerContext(tenant_id="tenant-a", owner_id="user-a")


@pytest.fixture()
def svc(tmp_path):
    return DeckCompilerService(workspace_dir=tmp_path)


def test_compile_returns_manifest_and_artifact(svc) -> None:
    resp = svc.compile_deck(_deck([_matrix_slide()]), strict_mode=False, caller=_caller())
    assert resp["status"] == "compiled"
    assert resp["revision"] == 1
    assert resp["deck_id"].startswith("dk_")
    assert resp["artifact"]["size_bytes"] > 0
    assert resp["artifact"]["pptx_uri"] == f"/v1/decks/{resp['deck_id']}/artifact"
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
