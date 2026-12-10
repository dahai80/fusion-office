from __future__ import annotations

import io
import zipfile

from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.util import Pt

from office_api.extract import extract_text


def pptx_bytes() -> bytes:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Pt(20), Pt(20), Pt(400), Pt(100))
    box.text_frame.text = "Quarterly revenue summary"
    slide2 = prs.slides.add_slide(prs.slide_layouts[6])
    box2 = slide2.shapes.add_textbox(Pt(20), Pt(20), Pt(400), Pt(100))
    box2.text_frame.text = "Risks and mitigations"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def docx_bytes() -> bytes:
    import docx as docx_lib

    document = docx_lib.Document()
    document.add_heading("Project Brief", level=1)
    document.add_paragraph("Scope covers the export pipeline.")
    document.add_paragraph("Timeline is two weeks.")
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def xlsx_bytes() -> bytes:
    # openpyxl writes inline strings, not a sharedStrings part — the site
    # reference contract targets real-world workbooks, so build one directly.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr(
            "xl/sharedStrings.xml",
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<si><t>region</t></si><si><t>amount</t></si><si><t>north</t></si></sst>",
        )
    return buf.getvalue()


def test_pptx_extraction_matches_site_contract() -> None:
    result = extract_text(pptx_bytes(), "pptx", "deck.pptx")
    assert result["name"] == "deck.pptx"
    assert result["truncated"] is False
    assert "## Slide 1" in result["text"]
    assert "Quarterly revenue summary" in result["text"]
    assert "## Slide 2" in result["text"]
    assert result["outline"][0].startswith("Quarterly revenue summary")
    assert len(result["outline"]) == 2
    assert result["pages"][0]["text"] == result["text"][:4000]


def test_docx_extraction_returns_paragraph_text() -> None:
    result = extract_text(docx_bytes(), "docx", "brief.docx")
    assert "Project Brief" in result["text"]
    assert "Scope covers the export pipeline." in result["text"]
    assert result["outline"][0] == "Project Brief"
    assert result["chars"] == len(result["text"])


def test_xlsx_extraction_reads_shared_strings() -> None:
    result = extract_text(xlsx_bytes(), "xlsx", "book.xlsx")
    assert "region" in result["text"]
    assert "north" in result["text"]
    assert result["outline"] == ["region", "amount", "north"]


def test_pages_partition_the_text() -> None:
    result = extract_text(docx_bytes(), "docx", "brief.docx")
    joined = "".join(page["text"] for page in result["pages"])
    assert joined == result["text"]
    assert [page["index"] for page in result["pages"]] == list(range(1, len(result["pages"]) + 1))


def test_text_over_cap_is_clipped_and_flagged() -> None:
    from unittest import mock

    from office_api.extract import MAX_TEXT_CHARS

    long_text = "word " * (MAX_TEXT_CHARS // 4)
    with mock.patch.dict(
        "office_api.extract.EXTRACTORS", {"docx": lambda content: (long_text, ["clip"])}
    ):
        result = extract_text(b"x" * 10, "docx", "big.docx")
    assert result["truncated"] is True
    assert result["chars"] == MAX_TEXT_CHARS
    assert len(result["text"]) == MAX_TEXT_CHARS


def test_xlsx_without_shared_strings_is_empty_not_error() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
    result = extract_text(buf.getvalue(), "xlsx", "empty.xlsx")
    assert result["text"] == ""
    assert result["outline"] == []
    assert result["chars"] == 0
    assert result["pages"] == []


def test_endpoint_extract_roundtrip(client: TestClient) -> None:
    response = client.post(
        "/v1/extract",
        files={
            "file": (
                "deck.pptx",
                pptx_bytes(),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "deck.pptx"
    assert body["chars"] == len(body["text"])
    assert body["pages"][0]["index"] == 1


def test_endpoint_name_form_field_overrides_filename(client: TestClient) -> None:
    response = client.post(
        "/v1/extract",
        files={"file": ("upload.bin", docx_bytes(), "application/octet-stream")},
        data={"name": "brief.docx"},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "brief.docx"


def test_endpoint_unsupported_format_is_415(client: TestClient) -> None:
    response = client.post(
        "/v1/extract",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 415


def test_endpoint_malformed_file_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/extract",
        files={"file": ("broken.docx", b"PK\x00\x00not a package", "application/octet-stream")},
    )
    assert response.status_code == 422


def test_endpoint_empty_file_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/extract",
        files={"file": ("empty.docx", b"", "application/octet-stream")},
    )
    assert response.status_code == 422
