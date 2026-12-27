import base64
import hashlib
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from office_api import main
from office_api.artifact_blobs import ArtifactAccessError, create_artifact_token, signed_artifact_query
from office_api.identity import CallerContext, caller_headers

TEST_SECRET = "test-secret-32-byte-minimum-value"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)
    monkeypatch.setattr(main, "deck_service", main.DeckCompilerService(workspace_dir=tmp_path))
    return TestClient(main.app)


def _headers(**kwargs):
    kwargs.setdefault("tenant", "tenant-a")
    kwargs.setdefault("owner", "user-a")
    return caller_headers(TEST_SECRET, **kwargs)


def _deck() -> dict:
    return {
        "schema_version": "1.0",
        "meta": {"title": "Deck", "language": "en-US"},
        "theme": {"theme_id": "tech_dark"},
        "slides": [{"slide_id": "s1", "layout": "comparison_matrix", "title": "Title",
            "citations": [{"ref_id": "R1", "label": "Source"}],
            "body": {"kind": "comparison_matrix", "columns": [{"key": "m", "header": "Work"}, {"key": "v", "header": "Result"}], "rows": [{"m": "A", "v": "B"}]},
        }],
    }


def _create(client) -> dict:
    response = client.post("/v1/decks/compile", json={"ast": _deck()}, headers=_headers())
    assert response.status_code == 200
    return response.json()


def _assert_blob_headers(response, artifact, expected: bytes) -> None:
    assert response.status_code == 200
    assert response.content == expected
    assert response.headers["Content-SHA256"] == hashlib.sha256(expected).hexdigest()
    assert response.headers["X-Artifact-Deck-Id"] == artifact["deck_id"]
    assert response.headers["X-Artifact-Revision"] == str(artifact["revision"])
    assert response.headers["Cache-Control"] == "private, no-store"


def test_signed_pptx_url_downloads_verified_blob(client, tmp_path) -> None:
    created = _create(client)
    artifact = created["artifact"]
    response = client.get(artifact["pptx_url"])
    assert str(tmp_path) not in artifact["pptx_url"]
    assert re.fullmatch(r"[a-f0-9]{32}", artifact["pptx_artifact_id"])
    expected = main.deck_service.read_artifact(created["deck_id"], 1, CallerContext("tenant-a", "user-a"))
    _assert_blob_headers(response, created, expected)
    assert response.headers["Content-Type"].startswith(main.PPTX_MIME)
    descriptor, _ = main.deck_service.read_blob(artifact["pptx_artifact_id"], "tenant-a")
    assert response.headers["X-Artifact-Revision"] == str(descriptor["revision"])


def test_bearer_token_downloads_same_blob(client) -> None:
    created = _create(client)
    artifact_id = created["artifact"]["pptx_artifact_id"]
    token = create_artifact_token(artifact_id, "tenant-a")
    response = client.get(f"/v1/artifacts/{artifact_id}", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.headers["Content-SHA256"] == created["artifact"]["sha256"]


@pytest.mark.parametrize("mutate", ["expired", "malformed", "signature"])
def test_invalid_query_credentials_are_401(client, mutate) -> None:
    created = _create(client)
    artifact_id = created["artifact"]["pptx_artifact_id"]
    query = signed_artifact_query(artifact_id, "tenant-a")
    if mutate == "expired":
        query = signed_artifact_query(artifact_id, "tenant-a", expires=1)
    elif mutate == "malformed":
        query["expires"] = "not-an-integer"
    else:
        query["signature"] = "0" * 64
    response = client.get(f"/v1/artifacts/{artifact_id}", params=query)
    assert response.status_code == 401
    assert response.json()["code"] == "E_ARTIFACT_AUTH"


def test_cross_tenant_credentials_are_403(client) -> None:
    created = _create(client)
    artifact_id = created["artifact"]["pptx_artifact_id"]
    response = client.get(f"/v1/artifacts/{artifact_id}", params=signed_artifact_query(artifact_id, "tenant-b"))
    assert response.status_code == 403
    assert response.json()["code"] == "E_ARTIFACT_AUTH"


@pytest.mark.parametrize("token", [
    "",
    "invalid",
    "W30.sig",
    base64.urlsafe_b64encode(b"null").decode("ascii").rstrip("=") + ".sig",
    base64.urlsafe_b64encode(b'{"tenant_id":null}').decode("ascii").rstrip("=") + ".sig",
])
def test_malformed_bearer_is_controlled_401(client, token) -> None:
    response = client.get(f"/v1/artifacts/{'f' * 32}", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["code"] == "E_ARTIFACT_AUTH"


def _blob_path(workspace: Path, digest: str) -> Path:
    return workspace / "blobs" / digest[:2] / digest


def test_missing_artifact_is_404(client) -> None:
    created = _create(client)
    artifact_id = created["artifact"]["pptx_artifact_id"]
    descriptor = main.deck_service.load_state(created["deck_id"])["artifacts"][artifact_id]
    _blob_path(Path(main.deck_service.workspace), descriptor["content_ref"]).unlink()
    response = client.get(created["artifact"]["pptx_url"])
    assert response.status_code == 404
    assert str(main.deck_service.workspace) not in response.text


def test_unknown_artifact_is_404(client) -> None:
    response = client.get(f"/v1/artifacts/{'f' * 32}", params=signed_artifact_query("f" * 32, "tenant-a"))
    assert response.status_code == 404


def test_storage_tampering_is_409(client, tmp_path) -> None:
    created = _create(client)
    artifact_id = created["artifact"]["pptx_artifact_id"]
    descriptor = main.deck_service.load_state(created["deck_id"])["artifacts"][artifact_id]
    _blob_path(tmp_path, descriptor["content_ref"]).write_bytes(b"tampered")
    response = client.get(created["artifact"]["pptx_url"])
    assert response.status_code == 409
    assert response.json()["code"] == "E_ARTIFACT_INTEGRITY"
    assert str(tmp_path) not in response.text


def test_contradictory_caller_tenant_is_403(client) -> None:
    created = _create(client)
    response = client.get(created["artifact"]["pptx_url"], headers=_headers(tenant="tenant-b"))
    assert response.status_code == 403


def test_missing_artifact_credentials_are_401(client) -> None:
    created = _create(client)
    response = client.get(f"/v1/artifacts/{created['artifact']['pptx_artifact_id']}")
    assert response.status_code == 401
    assert response.json()["code"] == "E_ARTIFACT_AUTH"


def test_artifact_auth_error_uses_explicit_status() -> None:
    import asyncio
    result = asyncio.run(main._handle_artifact_access(None, ArtifactAccessError("invalid artifact tenant")))
    assert result.status_code == 401


def test_legacy_preview_uri_downloads_png(client, monkeypatch) -> None:
    created = _create(client)
    import io
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), (240, 240, 240)).save(buffer, format="PNG")
    png_bytes = buffer.getvalue()

    async def fake_render(_path: Path, out_dir: Path, _dpi: int):
        out_dir.mkdir(parents=True)
        source = out_dir / "source-1.png"
        source.write_bytes(png_bytes)
        return [source]

    monkeypatch.setattr(main, "render_pages", fake_render)
    preview = client.post(f"/v1/decks/{created['deck_id']}/preview", headers=_headers(), json={"slide_ids": ["s1"], "dpi": 150})
    rendered = preview.json()["renders"][0]
    response = client.get(rendered["image_uri"], headers=_headers())
    assert response.status_code == 200
    assert response.content == png_bytes
    assert response.headers["Content-SHA256"] == hashlib.sha256(png_bytes).hexdigest()


def test_preview_materializes_blob_artifact_for_renderer(client, monkeypatch, tmp_path) -> None:
    # Blob-storage regression (2026-12-27): compile stores the pptx in the
    # content-addressed blob store, but the preview renderer needs a real
    # file on disk. The route must materialize it before rendering.
    created = _create(client)
    seen = {}
    import io
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), (240, 240, 240)).save(buffer, format="PNG")

    async def fake_render(path: Path, out_dir: Path, _dpi: int):
        seen["path"] = path
        out_dir.mkdir(parents=True)
        source = out_dir / "source-1.png"
        source.write_bytes(buffer.getvalue())
        return [source]

    monkeypatch.setattr(main, "render_pages", fake_render)
    response = client.post(f"/v1/decks/{created['deck_id']}/preview", headers=_headers(), json={"slide_ids": ["s1"], "dpi": 150})
    assert response.status_code == 200
    render_input = seen["path"]
    assert render_input.is_file()
    assert render_input.stat().st_size > 0
    assert str(tmp_path) not in str(render_input) or render_input.is_relative_to(tmp_path)


def test_cached_preview_reuses_artifact_descriptor(client, monkeypatch) -> None:
    created = _create(client)
    import io
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), (240, 240, 240)).save(buffer, format="PNG")

    async def fake_render(_path: Path, out_dir: Path, _dpi: int):
        out_dir.mkdir(parents=True)
        source = out_dir / "source-1.png"
        source.write_bytes(buffer.getvalue())
        return [source]

    monkeypatch.setattr(main, "render_pages", fake_render)
    first = client.post(f"/v1/decks/{created['deck_id']}/preview", headers=_headers(), json={"slide_ids": ["s1"], "dpi": 150}).json()
    second = client.post(f"/v1/decks/{created['deck_id']}/preview", headers=_headers(), json={"slide_ids": ["s1"], "dpi": 150}).json()
    assert second["cache_hits"] == 1
    assert second["renders"][0]["png_artifact_id"] == first["renders"][0]["png_artifact_id"]
    assert len(main.deck_service._load_state(created["deck_id"])["artifacts"]) == 2


def test_preview_returns_signed_png_blob(client, monkeypatch, tmp_path) -> None:
    created = _create(client)
    from PIL import Image
    import io
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), (240, 240, 240)).save(buffer, format="PNG")
    png_bytes = buffer.getvalue()

    async def fake_render(_path: Path, out_dir: Path, _dpi: int):
        out_dir.mkdir(parents=True)
        source = out_dir / "source-1.png"
        source.write_bytes(png_bytes)
        return [source]

    monkeypatch.setattr(main, "render_pages", fake_render)
    preview = client.post(f"/v1/decks/{created['deck_id']}/preview", headers=_headers(), json={"slide_ids": ["s1"], "dpi": 150})
    assert preview.status_code == 200
    rendered = preview.json()["renders"][0]
    assert re.fullmatch(r"[a-f0-9]{32}", rendered["png_artifact_id"])
    assert rendered["sha256"] == hashlib.sha256(png_bytes).hexdigest()
    assert str(tmp_path) not in json.dumps(rendered)
    response = client.get(rendered["png_url"])
    _assert_blob_headers(response, created, png_bytes)
    assert response.headers["Content-Type"].startswith("image/png")
    descriptor = main.deck_service.load_state(created["deck_id"])["artifacts"][rendered["png_artifact_id"]]
    assert descriptor["dpi"] == 150
    assert descriptor["page_index"] == 1
    assert _blob_path(tmp_path, descriptor["content_ref"]).stat().st_mode & 0o077 == 0
