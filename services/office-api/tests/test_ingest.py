from __future__ import annotations

import json
from io import BytesIO

import pytest
from docx import Document
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from pptx import Presentation

from office_api import main
from office_api.ingest import iter_sections, office_format, section_id


def docx_bytes() -> bytes:
    document = Document()
    document.add_heading("Q3 Review", level=1)
    document.add_paragraph("Revenue held steady through the quarter.")
    document.add_heading("Risks", level=2)
    document.add_paragraph("Single supplier dependency.")
    buf = BytesIO()
    document.save(buf)
    return buf.getvalue()


def xlsx_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Metrics"
    sheet.append(["metric", "value"])
    sheet.append(["uptime", 99.5])
    buf = BytesIO()
    workbook.save(buf)
    return buf.getvalue()


def pptx_bytes() -> bytes:
    deck = Presentation()
    layout = deck.slide_layouts[1]
    slide = deck.slides.add_slide(layout)
    slide.shapes.title.text = "Status"
    slide.placeholders[1].text_frame.paragraphs[0].text = "On track"
    buf = BytesIO()
    deck.save(buf)
    return buf.getvalue()


def test_office_format_accepts_supported_and_rejects_rest() -> None:
    assert office_format("report.DOCX") == "docx"
    with pytest.raises(ValueError):
        office_format("report.pdf")


def test_extract_sections_docx_sync(client: TestClient) -> None:
    response = client.post(
        "/v1/ingest/extract-sections",
        files={"file": ("plan.docx", docx_bytes(), "application/octet-stream")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["doc_sha256"]
    paths = [s["heading_path"] for s in body["sections"]]
    assert ["Q3 Review"] in paths
    assert ["Q3 Review", "Risks"] in paths
    risks = next(s for s in body["sections"] if s["heading_path"] == ["Q3 Review", "Risks"])
    assert "Single supplier dependency." in risks["markdown"]
    assert "## Risks" in body["markdown"]


def test_extract_sections_xlsx_sections_are_sheets(client: TestClient) -> None:
    response = client.post(
        "/v1/ingest/extract-sections",
        files={"file": ("metrics.xlsx", xlsx_bytes(), "application/octet-stream")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["sections"][0]["heading_path"] == ["Metrics"]
    assert body["sections"][0]["table_cells"][0] == ["metric", "value"]


def test_extract_sections_pptx_titles_become_headings(client: TestClient) -> None:
    response = client.post(
        "/v1/ingest/extract-sections",
        files={"file": ("deck.pptx", pptx_bytes(), "application/octet-stream")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["sections"][0]["heading_path"] == ["Status"]
    assert "On track" in body["sections"][0]["markdown"]


def test_extract_sections_stream_matches_sync(client: TestClient) -> None:
    payload = {"file": ("plan.docx", docx_bytes(), "application/octet-stream")}
    sync_body = client.post("/v1/ingest/extract-sections", files=payload).json()
    response = client.post(
        "/v1/ingest/extract-sections", files={**payload, "stream": (None, "true")}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    lines = [json.loads(line) for line in response.text.strip().split("\n")]
    summary = lines[-1]
    assert summary["done"] is True
    assert summary["doc_sha256"] == sync_body["doc_sha256"]
    assert summary["section_count"] == len(sync_body["sections"])
    assert lines[:-1] == sync_body["sections"]


def test_extract_sections_rejects_corrupt_file(client: TestClient) -> None:
    response = client.post(
        "/v1/ingest/extract-sections",
        files={"file": ("broken.docx", b"not a zip", "application/octet-stream")},
    )
    assert response.status_code == 422


def test_extract_sections_unsupported_format_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/ingest/extract-sections",
        files={"file": ("doc.pdf", b"%PDF-1.4", "application/octet-stream")},
    )
    assert response.status_code == 422


def test_large_non_stream_is_413_with_hint(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "STREAM_FORCE_BYTES", 8)
    response = client.post(
        "/v1/ingest/extract-sections",
        files={"file": ("plan.docx", docx_bytes(), "application/octet-stream")},
    )
    assert response.status_code == 413
    assert "stream=true" in response.json()["detail"]


def test_large_stream_allowed_when_forced(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "STREAM_FORCE_BYTES", 8)
    response = client.post(
        "/v1/ingest/extract-sections",
        files={
            "file": ("plan.docx", docx_bytes(), "application/octet-stream"),
            "stream": (None, "true"),
        },
    )
    assert response.status_code == 200


def test_section_id_deterministic() -> None:
    assert section_id(["A", "B"], 1) == section_id(["A", "B"], 1)
    assert section_id(["A", "B"], 1) != section_id(["A", "B"], 2)


def test_iter_sections_no_heading_yields_nothing() -> None:
    assert list(iter_sections("plain text without headings")) == []


def test_xlsx_write_round_trip(client: TestClient) -> None:
    markdown = "## Metrics\n\n| metric | value |\n|---|---|\n| uptime | 99.5 |\n| name | edge |\n"
    response = client.post("/v1/xlsx/write", data={"markdown": markdown})
    assert response.status_code == 200
    assert response.headers["X-Office-Doc-SHA256"]
    workbook = load_workbook(BytesIO(response.content))
    assert workbook.sheetnames == ["Metrics"]
    sheet = workbook["Metrics"]
    assert sheet["A1"].value == "metric"
    assert sheet["B2"].value == 99.5
    assert isinstance(sheet["B2"].value, float)


def test_xlsx_write_empty_markdown_creates_default_sheet(client: TestClient) -> None:
    response = client.post("/v1/xlsx/write", data={"markdown": "just a paragraph"})
    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content))
    assert workbook.sheetnames == ["Sheet1"]
