import json

import pytest
from fastapi.testclient import TestClient

from office_api import main
from office_api.identity import CallerContext, DeckAccessError, authenticate, caller_headers

TEST_SECRET = "test-secret-32-byte-minimum-value"

def identity_headers(**kwargs):
    kwargs.setdefault("tenant", "tenant-a")
    kwargs.setdefault("owner", "user-a")
    kwargs.setdefault("secret", TEST_SECRET)
    return caller_headers(**kwargs)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)
    monkeypatch.setattr(main, "deck_service", main.DeckCompilerService(workspace_dir=tmp_path))
    return TestClient(main.app)


def test_expired_identity_is_rejected(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)
    with pytest.raises(DeckAccessError, match="invalid caller identity"):
        authenticate(identity_headers(expires=1))


def test_identity_requires_valid_hmac(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)
    caller = authenticate(identity_headers())
    assert isinstance(caller, CallerContext)
    assert caller.tenant_id == "tenant-a"
    with pytest.raises(DeckAccessError, match="invalid caller identity"):
        authenticate(identity_headers(secret="wrong"))


def test_missing_identity_is_http_401(client):
    response = client.get("/v1/decks/dk_0123456789/manifest")
    assert response.status_code == 401
    assert response.json()["code"] == "E_CALLER_IDENTITY_REQUIRED"


def test_missing_identity_is_rejected(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)
    with pytest.raises(DeckAccessError, match="caller identity required"):
        authenticate({})


def test_invalid_identity_is_http_401(client):
    response = client.get("/v1/decks/dk_0123456789/manifest", headers=identity_headers(secret="wrong-secret-32-byte-minimum-value"))
    assert response.status_code == 401
    assert response.json()["code"] == "E_CALLER_IDENTITY_INVALID"


def test_cross_tenant_manifest_and_patch_are_forbidden_and_audited(client, caplog):
    created = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}, headers=identity_headers()).json()
    denied = client.get(f"/v1/decks/{created['deck_id']}/manifest", headers=identity_headers(tenant="tenant-b"))
    assert denied.status_code == 403
    assert denied.json()["code"] == "E_DECK_FORBIDDEN"
    denied_patch = client.patch(f"/v1/decks/{created['deck_id']}/slides", headers=identity_headers(tenant="tenant-b"), json={
        "expected_revision": 1, "operations": [{"op": "delete_slide", "slide_id": "s1"}],
    })
    assert denied_patch.status_code == 403
    audit = [record.getMessage() for record in caplog.records if record.getMessage().startswith("deck access denied")]
    assert len(audit) == 2
    for message, operation in zip(audit, ("get_manifest", "patch_slide")):
        assert "caller_tenant=tenant-b" in message
        assert "caller_owner=user-a" in message
        assert f"deck_id={created['deck_id']}" in message
        assert f"operation={operation}" in message
        assert "ts=" in message


def test_same_tenant_other_owner_is_forbidden(client):
    created = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}, headers=identity_headers()).json()
    response = client.get(f"/v1/decks/{created['deck_id']}/manifest", headers=identity_headers(owner="user-b"))
    assert response.status_code == 403


def test_admin_override_and_preview_owner_access(client, monkeypatch):
    created = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}, headers=identity_headers()).json()
    admin = client.get(f"/v1/decks/{created['deck_id']}/manifest", headers=identity_headers(tenant="tenant-b", role="admin"))
    assert admin.status_code == 200
    monkeypatch.setattr("office_api.deck_preview.soffice_binary", lambda: None)
    preview = client.post(f"/v1/decks/{created['deck_id']}/preview", headers=identity_headers(), json={"slide_ids": ["s1"], "dpi": 150})
    assert preview.status_code == 503


def test_cross_tenant_preview_and_artifact_are_forbidden(client):
    created = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}, headers=identity_headers()).json()
    for method, path in [("post", f"/v1/decks/{created['deck_id']}/preview"), ("get", f"/v1/decks/{created['deck_id']}/artifact")]:
        kwargs = {"json": {}} if method == "post" else {}
        response = getattr(client, method)(path, headers=identity_headers(tenant="tenant-b"), **kwargs)
        assert response.status_code == 403


def _store_state(deck_id: str) -> dict:
    return main.deck_service.load_state(deck_id)


def _write_store_state(deck_id: str, state: dict) -> None:
    main.deck_service.store.patch(deck_id, state["revision"], state)


def test_legacy_deck_is_quarantined(client, tmp_path):
    created = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}, headers=identity_headers()).json()
    state = _store_state(created["deck_id"])
    state.pop("tenant_id")
    _write_store_state(created["deck_id"], state)
    response = client.get(f"/v1/decks/{created['deck_id']}/manifest", headers=identity_headers())
    assert response.status_code == 403
    assert response.json()["code"] == "E_DECK_QUARANTINED"


def test_acl_member_can_read_but_other_owner_cannot(client, tmp_path):
    created = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}, headers=identity_headers()).json()
    state = _store_state(created["deck_id"])
    state["acl"] = ["user-b"]
    _write_store_state(created["deck_id"], state)
    allowed = client.get(f"/v1/decks/{created['deck_id']}/manifest", headers=identity_headers(owner="user-b"))
    assert allowed.status_code == 200
    denied = client.get(f"/v1/decks/{created['deck_id']}/manifest", headers=identity_headers(owner="user-c"))
    assert denied.status_code == 403


def test_admin_cannot_read_quarantined_legacy_deck(client, tmp_path):
    created = client.post("/v1/decks/compile", json={"ast": _matrix_deck()}, headers=identity_headers()).json()
    state = _store_state(created["deck_id"])
    state.pop("tenant_id")
    _write_store_state(created["deck_id"], state)
    response = client.get(f"/v1/decks/{created['deck_id']}/manifest", headers=identity_headers(role="admin"))
    assert response.status_code == 403
    assert response.json()["code"] == "E_DECK_QUARANTINED"


@pytest.mark.parametrize("deck_id", ["../escape", "dk_../../etc", "not-a-deck", "dk_123"])
def test_invalid_deck_id_does_not_create_workspace_entries(client, tmp_path, deck_id):
    response = client.get(f"/v1/decks/{deck_id}/manifest", headers=identity_headers())
    assert response.status_code == 404
    # Issue #141: only the SQLite store files live in the workspace root;
    # no per-deck directories are created for invalid ids.
    assert [p.name for p in tmp_path.iterdir() if not p.name.startswith("decks.db")] == []


def test_service_level_none_caller_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)
    svc = main.DeckCompilerService(workspace_dir=tmp_path)
    with pytest.raises(DeckAccessError) as exc:
        svc.compile_deck(_matrix_deck())
    assert exc.value.code == "E_CALLER_IDENTITY_REQUIRED"
    with pytest.raises(DeckAccessError) as exc:
        svc.read_artifact("dk_0123456789", 1)
    assert exc.value.code == "E_CALLER_IDENTITY_REQUIRED"


def test_short_identity_key_is_http_503(client, monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", "short")
    response = client.get("/v1/decks/dk_0123456789/manifest", headers=identity_headers())
    assert response.status_code == 503
    assert response.json()["code"] == "E_IDENTITY_CONFIGURATION"


def _matrix_deck() -> dict:
    return {
        "schema_version": "1.0",
        "meta": {"title": "Deck", "language": "en-US"},
        "theme": {"theme_id": "tech_dark"},
        "slides": [{"slide_id": "s1", "layout": "comparison_matrix", "title": "Title",
            "citations": [{"ref_id": "R1", "label": "Source"}],
            "body": {"kind": "comparison_matrix", "columns": [{"key": "m", "header": "Work"}, {"key": "v", "header": "Result"}], "rows": [{"m": "A", "v": "B"}]},
        }],
    }
