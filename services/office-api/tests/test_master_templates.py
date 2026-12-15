from __future__ import annotations

import io
import json
import zipfile

import openpyxl
import pytest
from docx import Document
from fastapi.testclient import TestClient
from pptx import Presentation

from office_api.main import PPTX_MIME, app
from office_api.pptx import build_deck

MASTERS = [
    "Fusion-Master-PPTX.pptx",
    "Fusion-Master-DOCX.docx",
    "Fusion-Master-XLSX.xlsx",
    "Fusion-Master-PDF.pdf",
]

TOKENS_NAME = "fusion-tokens.json"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def fetch_master(name: str) -> bytes:
    response = TestClient(app).get(f"/v1/templates/{name}")
    assert response.status_code == 200, response.text
    return response.content


def test_list_templates_returns_all_masters(client: TestClient) -> None:
    response = client.get("/v1/templates")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    names = {item["name"] for item in body["templates"]}
    assert set(MASTERS) | {TOKENS_NAME} <= names
    for item in body["templates"]:
        assert len(item["sha256"]) == 64
        assert item["size"] > 0


def test_get_master_pptx_roundtrip(client: TestClient) -> None:
    response = client.get(f"/v1/templates/{MASTERS[0]}")
    assert response.status_code == 200
    assert response.headers["content-type"] == PPTX_MIME
    deck = Presentation(io.BytesIO(response.content))
    assert len(deck.slides) == 9
    with zipfile.ZipFile(io.BytesIO(response.content)) as package:
        theme = package.read("ppt/theme/theme1.xml")
    assert b'name="Fusion"' in theme
    assert b'<a:srgbClr val="0071E3"/>' in theme


def test_get_master_docx_opens_with_styles(client: TestClient) -> None:
    doc = Document(io.BytesIO(fetch_master("Fusion-Master-DOCX.docx")))
    style_names = {style.name for style in doc.styles}
    assert {"Fusion Quote", "Fusion Caption"} <= style_names


def test_get_master_xlsx_opens_with_sheets(client: TestClient) -> None:
    workbook = openpyxl.load_workbook(io.BytesIO(fetch_master("Fusion-Master-XLSX.xlsx")))
    assert workbook.sheetnames == ["封面", "数据录入", "报表示例", "设计令牌"]


def test_get_master_pdf_is_a_pdf(client: TestClient) -> None:
    data = fetch_master("Fusion-Master-PDF.pdf")
    assert data.startswith(b"%PDF")
    assert data.rstrip().endswith(b"%%EOF")


def test_get_tokens_json(client: TestClient) -> None:
    response = client.get(f"/v1/templates/{TOKENS_NAME}")
    assert response.status_code == 200
    tokens = json.loads(response.content)
    assert tokens["color"]["primary"] == "#0071E3"


def test_tokens_endpoint_from_master_name(client: TestClient) -> None:
    response = client.get("/v1/templates/Fusion-Master-PPTX.pptx/tokens")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    tokens = body["tokens"]
    assert tokens["accent"] == "0071E3"
    assert tokens["text_primary"] == "0F172A"
    assert tokens["bg"] == "FFFFFF"


def test_tokens_endpoint_from_tokens_file(client: TestClient) -> None:
    response = client.get(f"/v1/templates/{TOKENS_NAME}/tokens")
    assert response.status_code == 200
    body = response.json()
    assert body["tokens"]["accent"] == "0071E3"


def test_tokens_endpoint_unknown_404(client: TestClient) -> None:
    response = client.get("/v1/templates/Not-A-Master.pptx/tokens")
    assert response.status_code == 404


def test_get_unknown_template_404_lists_known(client: TestClient) -> None:
    response = client.get("/v1/templates/Not-A-Master.pptx")
    assert response.status_code == 404
    assert "Fusion-Master-PPTX.pptx" in response.json()["detail"]
    response = client.get("/v1/templates/../pyproject.toml")
    assert response.status_code in (404, 422)


def test_build_deck_on_fusion_master(client: TestClient) -> None:
    master = fetch_master(MASTERS[0])
    written = build_deck(
        master,
        [
            {"layout": "Title and Content", "title": "季度回顾", "body": ["营收", "风险"]},
            {"title": "谢谢"},
        ],
    )
    deck = Presentation(io.BytesIO(written))
    # default keeps the master as a style source: template's own slides drop
    assert len(deck.slides) == 2
    assert deck.slides[0].shapes.title.text == "季度回顾"
    with zipfile.ZipFile(io.BytesIO(written)) as package:
        assert b'name="Fusion"' in package.read("ppt/theme/theme1.xml")


def test_build_deck_keep_template_slides(client: TestClient) -> None:
    master = fetch_master(MASTERS[0])
    written = build_deck(
        master,
        [{"layout": "Title and Content", "title": "季度回顾", "body": ["营收"]}],
        keep_template_slides=True,
    )
    deck = Presentation(io.BytesIO(written))
    assert len(deck.slides) == 10  # 9 master slides + 1 appended
    assert deck.slides[9].shapes.title.text == "季度回顾"
