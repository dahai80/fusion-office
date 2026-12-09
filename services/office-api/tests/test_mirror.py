from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from office_api import mirror


@pytest.fixture()
def mirror_ok(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    calls: list[dict] = []

    def fake_post_json(payload: dict) -> dict:
        calls.append(payload)
        return {
            "jsonrpc": "2.0",
            "id": 1,
            "result": {"artifact": {"id": "art_mirror_1", "deduplicated": False}},
        }

    monkeypatch.setattr(mirror, "MIRROR_ENABLED", True)
    monkeypatch.setattr(mirror, "post_json", fake_post_json)
    return calls


def test_write_mirrors_and_returns_artifact_header(
    client: TestClient, mirror_ok: list[dict]
) -> None:
    response = client.post(
        "/v1/xlsx/write",
        data={"markdown": "## Metrics\n\n| k | v |\n|---|---|\n| a | 1 |"},
        headers={"X-Tenant-Id": "t1", "X-Caller-User-Id": "u1"},
    )
    assert response.status_code == 200
    assert response.headers["X-Office-Artifact-Id"] == "art_mirror_1"
    params = mirror_ok[0]["params"]
    assert params["metadata"]["office_format"] == "xlsx"
    assert params["metadata"]["tenant_id"] == "t1"
    assert params["owner_user_id"] == "u1"
    assert params["idempotency_key"].startswith("xlsx:")


def test_mirror_failure_does_not_break_write(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(payload: dict) -> dict:
        raise OSError("connection refused")

    monkeypatch.setattr(mirror, "MIRROR_ENABLED", True)
    monkeypatch.setattr(mirror, "post_json", boom)
    response = client.post("/v1/docx/write", data={"markdown": "# Title\n\ntext"})
    assert response.status_code == 200
    assert "X-Office-Artifact-Id" not in response.headers


def test_mirror_disabled_skips_call(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []
    monkeypatch.setattr(mirror, "MIRROR_ENABLED", False)
    monkeypatch.setattr(mirror, "post_json", lambda p: calls.append(p) or {})
    response = client.post("/v1/docx/write", data={"markdown": "# Title\n\ntext"})
    assert response.status_code == 200
    assert calls == []


def test_pptx_ops_mode_does_not_mirror(client: TestClient, mirror_ok: list[dict]) -> None:
    ops = [{"title": "Slide", "body": ["line"]}]
    response = client.post(
        "/v1/pptx/write", data={"slides": __import__("json").dumps(ops), "format": "ops"}
    )
    assert response.status_code == 200
    assert mirror_ok == []


def test_pptx_markdown_mode_mirrors(client: TestClient, mirror_ok: list[dict]) -> None:
    response = client.post(
        "/v1/pptx/write",
        data={"slides": "# Deck\n\n## Slide One\n\nbody", "format": "markdown"},
    )
    assert response.status_code == 200
    assert response.headers["X-Office-Artifact-Id"] == "art_mirror_1"
    assert mirror_ok[0]["params"]["metadata"]["office_format"] == "pptx"
