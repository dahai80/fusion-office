# HTTP contract for /v1/decks/* (spec section two, REST binding).
import pytest
from fastapi.testclient import TestClient

from office_api import main
from office_api.identity import caller_headers

TEST_SECRET = "test-secret-32-byte-minimum-value"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)
    monkeypatch.setattr(main, "deck_service", main.DeckCompilerService(workspace_dir=tmp_path))
    return TestClient(main.app, headers=caller_headers(TEST_SECRET, "tenant-a", "user-a"))


def _matrix_deck() -> dict:
    return {
        "schema_version": "1.0",
        "meta": {"title": "RSI 洞察报告", "language": "zh-CN"},
        "theme": {"theme_id": "tech_dark"},
        "slides": [{
            "slide_id": "s1", "layout": "comparison_matrix",
            "title": "自改进范式正从数据自举转向架构级自修改",
            "citations": [{"ref_id": "R1", "label": "STaR 2022"}],
            "body": {
                "kind": "comparison_matrix",
                "columns": [{"key": "m", "header": "代表工作"}, {"key": "v", "header": "验证", "highlight": True}],
                "rows": [{"m": "STaR", "v": "过滤"}, {"m": "SRM", "v": "judge"}],
            },
        }],
    }


def test_schema_endpoint_shape(client) -> None:
    r = client.get("/v1/decks/schema")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == "1.0"
    assert set(body["themes"]) == {"exec_light", "tech_dark", "academic_clean"}
    assert body["layout_budgets"]["comparison_matrix"]["max_columns"] == 5
    assert "W_CONSECUTIVE_LAYOUT" in body["diagnostic_codes"]
    assert "DeckAST" in body["json_schema"]["$defs"] or "properties" in body["json_schema"]


def test_compile_endpoint_roundtrip(client) -> None:
    r = client.post("/v1/decks/compile", json={"ast": _matrix_deck(), "options": {"strict_mode": False}})
    assert r.status_code == 200
    body = r.json()
    assert body["deck_id"].startswith("dk_")
    assert body["revision"] == 1
    manifest = client.get(f"/v1/decks/{body['deck_id']}/manifest")
    assert manifest.status_code == 200
    assert manifest.json()["latest_revision"] == 1


def test_compile_invalid_ast_is_422(client) -> None:
    deck = _matrix_deck()
    deck["slides"][0]["layout"] = "cover"
    r = client.post("/v1/decks/compile", json={"ast": deck})
    assert r.status_code == 422


def test_compile_strict_blocks_on_errors(client) -> None:
    deck = _matrix_deck()
    deck["slides"][0]["body"]["columns"] = [{"key": f"k{i}", "header": "列"} for i in range(6)]
    deck["slides"][0]["body"]["rows"] = [{f"k{i}": "值" for i in range(6)}]
    r = client.post("/v1/decks/compile", json={"ast": deck, "options": {"strict_mode": True}})
    assert r.status_code == 422


def test_patch_conflict_maps_to_409(client) -> None:
    deck_id = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}).json()["deck_id"]
    r = client.patch(f"/v1/decks/{deck_id}/slides", json={
        "expected_revision": 42,
        "operations": [{"op": "replace_slide", "slide_id": "s1", "slide": _matrix_deck()["slides"][0]}],
    })
    assert r.status_code == 409
    body = r.json()
    assert body["code"] == "E_REVISION_MISMATCH"
    assert body["latest_revision"] == 1
    assert body["slide_manifest"][0]["slide_id"] == "s1"


def test_patch_unknown_slide_maps_to_404(client) -> None:
    deck_id = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}).json()["deck_id"]
    r = client.patch(f"/v1/decks/{deck_id}/slides", json={
        "expected_revision": 1,
        "operations": [{"op": "delete_slide", "slide_id": "ghost"}],
    })
    assert r.status_code == 404
    assert r.json()["code"] == "E_SLIDE_ID_NOT_FOUND"


def test_preview_without_soffice_is_503(client, monkeypatch) -> None:
    deck_id = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}).json()["deck_id"]
    monkeypatch.setattr("office_api.deck_preview.soffice_binary", lambda: None)
    r = client.post(f"/v1/decks/{deck_id}/preview", json={"slide_ids": ["s1"], "dpi": 150})
    assert r.status_code == 503
    assert r.json()["code"] == "E_RENDER_POOL_UNAVAILABLE"


def test_artifact_download_streaming(client) -> None:
    deck_id = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}).json()["deck_id"]
    r = client.get(f"/v1/decks/{deck_id}/artifact")
    assert r.status_code == 200
    assert r.content[:2] == b"PK"
    assert "attachment" in r.headers["content-disposition"]


def test_artifact_filename_uses_deck_title(client) -> None:
    # User feedback 2027-01-01: dk_… filenames are unreadable in the
    # download folder — the AST meta.title names the file instead.
    import urllib.parse

    deck_id = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}).json()["deck_id"]
    r = client.get(f"/v1/decks/{deck_id}/artifact")
    assert r.status_code == 200
    cd = r.headers["content-disposition"]
    assert "filename*=UTF-8''" in cd
    assert urllib.parse.quote("RSI 洞察报告.pptx", safe="") in cd


def test_artifact_filename_revision_keeps_title(client) -> None:
    import urllib.parse

    deck_id = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}).json()["deck_id"]
    r = client.get(f"/v1/decks/{deck_id}/artifact", params={"revision": 1})
    assert r.status_code == 200
    assert urllib.parse.quote("RSI 洞察报告_r1.pptx", safe="") in r.headers["content-disposition"]

