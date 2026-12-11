from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile

from fastapi.testclient import TestClient

from office_api.mppx_write import write_mppx_from_markdown
from office_api.pdf_write import write_pdf_from_markdown

TASK_MD = """# Plan

| 任务 | 开始 | 工期 | 依赖 |
|------|------|------|------|
| 需求评审 | 2026-12-10 | 2 | |
| 开发 | 2026-12-12 | 5 | 1 |
| 发布 | 2026-12-19 | 0 | 1,2 |
"""


def test_pdf_write_produces_real_pdf_with_cjk() -> None:
    written = write_pdf_from_markdown("# 项目总结\n\n正文段落，中文与 English 混排。\n")
    assert written.startswith(b"%PDF-")
    # CJK text rides on the STSong-Light CID font; presence of the font
    # resource in the PDF proves the registration path ran.
    assert b"STSong-Light" in written or b"STSong" in written


def test_pdf_write_renders_pipe_tables() -> None:
    written = write_pdf_from_markdown("| A | B |\n|---|---|\n| 1 | 2 |\n")
    assert written.startswith(b"%PDF-")


def test_mppx_write_produces_mspdi_tasks() -> None:
    written = write_mppx_from_markdown(TASK_MD)
    root = ET.fromstring(written)
    ns = "{http://schemas.microsoft.com/project}"
    tasks = root.findall(f"{ns}Tasks/{ns}Task")
    assert [t.findtext(f"{ns}Name") for t in tasks] == ["需求评审", "开发", "发布"]
    assert tasks[1].findtext(f"{ns}Start") == "2026-12-12T00:00:00"
    assert tasks[1].findtext(f"{ns}Duration") == "PT40H0M0S"
    assert tasks[2].find(f"{ns}Milestone") is not None
    links = tasks[2].findall(f"{ns}PredecessorLink/{ns}PredecessorUID")
    assert [link.text for link in links] == ["1", "2"]


def test_mppx_write_requires_a_table() -> None:
    import pytest

    with pytest.raises(ValueError, match="pipe table"):
        write_mppx_from_markdown("just paragraphs\n")


def test_mppx_write_rejects_unknown_predecessor() -> None:
    import pytest

    with pytest.raises(ValueError, match="outside the task list"):
        write_mppx_from_markdown("| Task | Deps |\n|------|------|\n| A | 9 |\n")


def test_mppx_write_resolves_name_deps_and_markers() -> None:
    # Issue #107: an LLM draft writes task names, em-dashes and 无 in the
    # deps column — those must resolve or mean "no predecessor", not 422.
    markdown = """# 项目排期

| Name | Start | Duration | Deps |
|------|-------|----------|------|
| 需求评审 | 2024-06-03 | 3天 | — |
| 开发 | 2024-06-06 | 10天 | 需求评审 |
| 测试上线 | 2024-06-17 | 5天 | 开发, 无 |
"""
    root = ET.fromstring(write_mppx_from_markdown(markdown))
    ns = "{http://schemas.microsoft.com/project}"
    tasks = root.findall(f"{ns}Tasks/{ns}Task")
    links = [
        [link.text for link in t.findall(f"{ns}PredecessorLink/{ns}PredecessorUID")] for t in tasks
    ]
    assert links == [[], ["1"], ["2"]]


def test_mppx_write_deps_mixed_numeric_and_prefix() -> None:
    markdown = """| Task | Deps |
|------|------|
| 设计 | |
| 开发 | 1 |
| 开发联调 | 1, 开发 |
| 上线 | 开发联 |
"""
    root = ET.fromstring(write_mppx_from_markdown(markdown))
    ns = "{http://schemas.microsoft.com/project}"
    tasks = root.findall(f"{ns}Tasks/{ns}Task")
    links = [
        [link.text for link in t.findall(f"{ns}PredecessorLink/{ns}PredecessorUID")] for t in tasks
    ]
    # "开发联" is a unique prefix of 开发联调 only — 开发 is not a prefix of it.
    assert links == [[], ["1"], ["1", "2"], ["3"]]


def test_mppx_write_ambiguous_prefix_is_rejected() -> None:
    import pytest

    # "开发" is an exact task name here, so it resolves exactly; ambiguity
    # needs a token with NO exact match but two prefix matches.
    resolved = write_mppx_from_markdown(
        "| Task | Deps |\n|------|------|\n| 开发 | |\n| 开发联调 | |\n| X | 开发 |\n"
    )
    assert b"PredecessorLink" in resolved
    with pytest.raises(ValueError, match="ambiguous predecessor"):
        write_mppx_from_markdown(
            "| Task | Deps |\n|------|------|\n| 开发评审 | |\n| 开发上线 | |\n| X | 开发 |\n"
        )


def test_endpoint_pdf_write_roundtrip(client: TestClient) -> None:
    response = client.post("/v1/pdf/write", data={"markdown": "# Title\n\nBody.\n"})
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    assert "X-Office-Doc-SHA256" in response.headers


def test_endpoint_mppx_write_roundtrip(client: TestClient) -> None:
    response = client.post("/v1/mppx/write", data={"markdown": TASK_MD})
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/xml"
    assert b"PredecessorLink" in response.content


def test_endpoint_mppx_write_bad_date_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/mppx/write",
        data={"markdown": "| Task | Start |\n|------|-------|\n| A | soon |\n"},
    )
    assert response.status_code == 422


def test_endpoint_pdf_envelope_mode(client: TestClient) -> None:
    response = client.post(
        "/v1/pdf/write",
        data={"markdown": "# T\n", "artifact_mode": "index+preview"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["artifact"]["kind"] == "pdf"


def test_pdf_parsing_still_works_on_written_file() -> None:
    # The bytes must stay a self-contained single-entry-zip-free PDF; a
    # zip-signature check guards against accidental package confusion.
    written = write_pdf_from_markdown("# T\n")
    assert not zipfile.is_zipfile(__import__("io").BytesIO(written))
