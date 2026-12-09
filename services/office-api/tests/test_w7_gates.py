from __future__ import annotations

import io

import openpyxl
import pytest
from fastapi.testclient import TestClient

from office_api import main, mirror


def _big_xlsx_bytes(rows: int) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["col1", "col2"])
    for i in range(rows):
        ws.append([f"row-{i}", i])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_w7_large_file_requires_stream_flag(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Gate (plan 4.6/6.2): >50MB without stream=true must be rejected with a
    # 413 naming the fix; the threshold is lowered here so the gate stays fast.
    monkeypatch.setattr(main, "STREAM_FORCE_BYTES", 200)
    content = _big_xlsx_bytes(50)
    assert len(content) > 200
    response = client.post(
        "/v1/ingest/extract-sections",
        files={"file": ("big.xlsx", content)},
        data={"stream": "false"},
    )
    assert response.status_code == 413
    assert "stream=true" in response.json()["detail"]
    ok = client.post(
        "/v1/ingest/extract-sections",
        files={"file": ("big.xlsx", content)},
        data={"stream": "true"},
    )
    assert ok.status_code == 200
    assert ok.text.rstrip().endswith("}")


def test_w7_tenant_isolation_in_mirror(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Gate (plan 6.3): the same markdown under different tenants must produce
    # separate artifacts (session_id carries the tenant; idempotency_key does
    # not collapse across tenants).
    calls: list[dict] = []

    def fake_post_json(payload: dict) -> dict:
        calls.append(payload)
        return {
            "jsonrpc": "2.0",
            "id": 1,
            "result": {"artifact": {"id": f"art_{len(calls)}", "deduplicated": False}},
        }

    monkeypatch.setattr(mirror, "MIRROR_ENABLED", True)
    monkeypatch.setattr(mirror, "post_json", fake_post_json)
    markdown = "## Shared\n\n| a | b |\n|---|---|\n| 1 | 2 |"
    for tenant in ("t1", "t2"):
        response = client.post(
            "/v1/xlsx/write",
            data={"markdown": markdown},
            headers={"X-Tenant-Id": tenant},
        )
        assert response.status_code == 200
    sessions = [c["params"]["session_id"] for c in calls]
    keys = [c["params"]["idempotency_key"] for c in calls]
    assert sessions[0] != sessions[1]
    assert "t1" in sessions[0] and "t2" in sessions[1]
    # content-addressed key is identical, but tenant scoping keeps artifacts apart
    assert keys[0] == keys[1]


@pytest.mark.parametrize(
    ("fmt", "data"),
    [
        ("docx", {"markdown": "# T\n\ntext"}),
        ("xlsx", {"markdown": "## S\n\n| a | 1 |"}),
        ("pptx", {"slides": "## Slide 1\n\ntext", "format": "markdown"}),
    ],
)
def test_w7_write_endpoints_live(client: TestClient, fmt: str, data: dict) -> None:
    # Gate (plan 6.4): all three write legs answer 200 - no degradation branch.
    response = client.post(f"/v1/{fmt}/write", data=data)
    assert response.status_code == 200
    assert "X-Office-Doc-SHA256" in response.headers
