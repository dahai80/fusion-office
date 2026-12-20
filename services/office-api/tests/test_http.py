from __future__ import annotations

import hashlib
import json
from io import BytesIO

import pytest
from docx import Document
from fastapi.testclient import TestClient
from openpyxl import Workbook
from pptx import Presentation

from office_api import main


def xlsx_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Monitoring"
    sheet.append(["pollutant", "conc_mg_l"])
    sheet.append(["COD", 42.5])
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def docx_bytes() -> bytes:
    document = Document()
    document.add_paragraph("Site: {{site}} {{missing}}")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def pptx_bytes() -> bytes:
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "Kickoff"
    slide.placeholders[1].text_frame.text = "Agenda item"
    slide.notes_slide.notes_text_frame.text = "say hello"
    buffer = BytesIO()
    deck.save(buffer)
    return buffer.getvalue()


def test_health_and_ready(client: TestClient) -> None:
    body = client.get("/healthz").json()
    assert body["status"] == "ok"
    assert body["version"]
    assert body["deploy_id"]  # dev default or a stamped deploy identity
    assert client.get("/readyz").json()["status"] == "ready"


def test_healthz_deploy_id_from_env(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FUSION_OFFICE_DEPLOY_ID", "abc1234")
    assert client.get("/healthz").json()["deploy_id"] == "abc1234"


def test_health_alias_matches_healthz(client: TestClient) -> None:
    # Issue #150: the rest of the loopback plane answers /health; /healthz
    # alone made convention-following probes mark a healthy service down.
    assert client.get("/health").json() == client.get("/healthz").json()
    assert client.get("/health").status_code == 200


def test_deploy_id_from_wheel_install_stamp(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    root = tmp_path / "fusion-office"
    installed = root / ".venv/lib/python3.12/site-packages/office_api/main.py"
    installed.parent.mkdir(parents=True)
    (root / "DEPLOY_ID").write_text("7b9e7e4e\n", encoding="utf-8")
    monkeypatch.delenv("FUSION_OFFICE_DEPLOY_ID", raising=False)
    monkeypatch.setattr(main, "__file__", str(installed))
    assert main._deploy_id() == "7b9e7e4e"


def test_deploy_id_from_source_checkout_stamp(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    root = tmp_path / "fusion-office"
    source = root / "services/office-api/src/office_api/main.py"
    source.parent.mkdir(parents=True)
    (root / "DEPLOY_ID").write_text("source-sha\n", encoding="utf-8")
    monkeypatch.delenv("FUSION_OFFICE_DEPLOY_ID", raising=False)
    monkeypatch.setattr(main, "__file__", str(source))
    assert main._deploy_id() == "source-sha"


def test_deploy_id_from_explicit_stamp_path(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    stamp = tmp_path / "DEPLOY_ID"
    stamp.write_text("explicit-sha\n", encoding="utf-8")
    monkeypatch.delenv("FUSION_OFFICE_DEPLOY_ID", raising=False)
    monkeypatch.setenv("FUSION_OFFICE_DEPLOY_ID_FILE", str(stamp))
    monkeypatch.setattr(main, "__file__", str(tmp_path / "site-packages/office_api/main.py"))
    assert main._deploy_id() == "explicit-sha"


def test_parse_endpoint_returns_tables(client: TestClient) -> None:
    response = client.post(
        "/v1/xlsx/parse",
        files={"file": ("monitoring.xlsx", xlsx_bytes())},
    )

    assert response.status_code == 200
    sheets = response.json()["sheets"]
    assert sheets[0]["name"] == "Monitoring"
    assert sheets[0]["tables"][0]["rows"] == [["COD", 42.5]]


def test_parse_endpoint_sketch_mode_reports_no_cell_data(client: TestClient) -> None:
    response = client.post(
        "/v1/xlsx/parse",
        files={"file": ("monitoring.xlsx", xlsx_bytes())},
        data={"mode": "sketch"},
    )

    assert response.status_code == 200
    sheet = response.json()["sheets"][0]
    assert sheet["rows"] == 2
    assert sheet["blocks"] == [
        {"range": "A1:B2", "rows": 2, "cols": 2, "headers": ["pollutant", "conc_mg_l"]}
    ]


def test_parse_endpoint_region_mode_answers_absolute_ranges(client: TestClient) -> None:
    response = client.post(
        "/v1/xlsx/parse",
        files={"file": ("monitoring.xlsx", xlsx_bytes())},
        data={"sheet": "Monitoring", "region": "B1:B2"},
    )

    assert response.status_code == 200
    table = response.json()["sheets"][0]["tables"][0]
    assert table["range"] == "B1:B2"
    assert table["headers"] == ["conc_mg_l"]
    assert table["rows"] == [[42.5]]


def test_parse_endpoint_region_mode_over_cap_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/xlsx/parse",
        files={"file": ("monitoring.xlsx", xlsx_bytes())},
        data={"sheet": "Monitoring", "region": "A1:ZZZ100"},
    )

    assert response.status_code == 422
    assert "cell cap" in response.json()["detail"]


def test_fill_endpoint_returns_docx_with_headers(client: TestClient) -> None:
    response = client.post(
        "/v1/docx/fill",
        files={"file": ("template.docx", docx_bytes())},
        data={"values": json.dumps({"site": "Plant A"})},
    )

    assert response.status_code == 200
    body = response.content
    assert response.headers["content-type"].startswith(main.DOCX_MIME)
    assert response.headers["X-Office-Doc-SHA256"] == hashlib.sha256(body).hexdigest()
    assert response.headers["X-Office-Unfilled"] == "missing"
    filled = Document(BytesIO(body))
    assert filled.paragraphs[0].text == "Site: Plant A "


def test_malformed_xlsx_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/xlsx/parse",
        files={"file": ("broken.xlsx", b"not a zip")},
    )

    assert response.status_code == 422
    assert "detail" in response.json()


def test_malformed_docx_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/docx/fill",
        files={"file": ("broken.docx", b"not a zip")},
        data={"values": "{}"},
    )

    assert response.status_code == 422


def test_values_must_be_a_json_object(client: TestClient) -> None:
    response = client.post(
        "/v1/docx/fill",
        files={"file": ("template.docx", docx_bytes())},
        data={"values": "[1, 2]"},
    )

    assert response.status_code == 422


def test_oversized_upload_is_413(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "MAX_BYTES", 8)
    response = client.post(
        "/v1/xlsx/parse",
        files={"file": ("big.xlsx", xlsx_bytes())},
    )

    assert response.status_code == 413


def test_pptx_parse_endpoint_returns_slides(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/parse",
        files={"file": ("kickoff.pptx", pptx_bytes())},
    )

    assert response.status_code == 200
    slides = response.json()["slides"]
    assert slides[0]["title"] == "Kickoff"
    assert slides[0]["body"] == ["Agenda item"]
    assert slides[0]["notes"] == "say hello"


def test_pptx_write_endpoint_modifies_and_returns_deck(client: TestClient) -> None:
    ops = [{"index": 1, "title": "Renamed", "body": ["new line"], "notes": "updated"}]
    response = client.post(
        "/v1/pptx/write",
        files={"file": ("kickoff.pptx", pptx_bytes())},
        data={"slides": json.dumps(ops)},
    )

    assert response.status_code == 200
    body = response.content
    assert response.headers["content-type"].startswith(main.PPTX_MIME)
    assert response.headers["X-Office-Doc-SHA256"] == hashlib.sha256(body).hexdigest()
    reopened = Presentation(BytesIO(body))
    assert reopened.slides[0].shapes.title.text == "Renamed"


def test_pptx_write_endpoint_creates_deck_without_file(client: TestClient) -> None:
    ops = [{"title": "Fresh", "body": ["one", "two"]}]
    response = client.post(
        "/v1/pptx/write",
        data={"slides": json.dumps(ops)},
    )

    assert response.status_code == 200
    parsed = client.post(
        "/v1/pptx/parse",
        files={"file": ("deck.pptx", response.content)},
    ).json()
    assert parsed["slides"][0]["title"] == "Fresh"
    assert parsed["slides"][0]["body"] == ["one", "two"]


def test_pptx_malformed_file_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/parse",
        files={"file": ("broken.pptx", b"not a zip")},
    )

    assert response.status_code == 422
    assert "detail" in response.json()


def test_pptx_slides_must_be_an_array_of_objects(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/write",
        data={"slides": json.dumps({"title": "not a list"})},
    )

    assert response.status_code == 422

    response = client.post(
        "/v1/pptx/write",
        data={"slides": "not json"},
    )

    assert response.status_code == 422


def docx_parse_bytes() -> bytes:
    document = Document()
    document.add_heading("Overview", level=1)
    document.add_paragraph("Body paragraph.")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_docx_parse_endpoint_returns_blocks(client: TestClient) -> None:
    response = client.post(
        "/v1/docx/parse",
        files={"file": ("report.docx", docx_parse_bytes())},
    )

    assert response.status_code == 200
    assert response.json()["blocks"] == [
        {"kind": "heading", "level": 1, "text": "Overview"},
        {"kind": "para", "text": "Body paragraph."},
    ]


def test_docx_parse_endpoint_rejects_malformed_file(client: TestClient) -> None:
    response = client.post(
        "/v1/docx/parse",
        files={"file": ("broken.docx", b"not a zip")},
    )

    assert response.status_code == 422
    assert "detail" in response.json()


def test_docx_write_endpoint_returns_document(client: TestClient) -> None:
    markdown = "# Plan\n\nShip it.\n\n| a | b |\n| 1 | 2 |"
    response = client.post(
        "/v1/docx/write",
        data={"markdown": markdown},
    )

    assert response.status_code == 200
    body = response.content
    assert response.headers["content-type"].startswith(main.DOCX_MIME)
    assert response.headers["X-Office-Doc-SHA256"] == hashlib.sha256(body).hexdigest()
    reopened = Document(BytesIO(body))
    assert reopened.paragraphs[0].text == "Plan"
    assert reopened.paragraphs[1].text == "Ship it."
    assert reopened.tables[0].cell(1, 0).text == "1"


def test_pptx_write_markdown_mode_regenerates_deck(client: TestClient) -> None:
    markdown = "# Kickoff\n\nAgenda item\n\n## Wrap"
    response = client.post(
        "/v1/pptx/write",
        data={"slides": markdown, "format": "markdown"},
    )

    assert response.status_code == 200
    assert response.headers["X-Office-Slide-Count"] == "2"
    parsed = client.post(
        "/v1/pptx/parse",
        files={"file": ("deck.pptx", response.content)},
    ).json()
    assert [slide["title"] for slide in parsed["slides"]] == ["Kickoff", "Wrap"]
    assert parsed["slides"][0]["body"] == ["Agenda item"]


def test_pptx_write_rejects_unknown_format(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/write",
        data={"slides": "[]", "format": "html"},
    )

    assert response.status_code == 422
    assert "format" in response.json()["detail"]
