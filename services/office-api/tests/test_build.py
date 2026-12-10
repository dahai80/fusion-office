from __future__ import annotations

import io

from fastapi.testclient import TestClient
from pptx import Presentation

from office_api.pptx import build_deck


def template_bytes() -> bytes:
    prs = Presentation()
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def reopen(content: bytes) -> Presentation:
    return Presentation(io.BytesIO(content))


def test_build_appends_slides_in_order() -> None:
    written = build_deck(
        template_bytes(),
        [
            {"layout": "Title Slide", "title": "Q4 Review", "notes": "open with revenue"},
            {"layout": "Title and Content", "title": "Risks", "body": ["supply", "demand"]},
        ],
    )
    deck = reopen(written)
    assert len(deck.slides) == 2
    assert deck.slides[0].shapes.title.text == "Q4 Review"
    assert deck.slides[0].notes_slide.notes_text_frame.text == "open with revenue"
    assert deck.slides[1].shapes.title.text == "Risks"
    lines = [
        p.text
        for shape in deck.slides[1].placeholders
        if shape.has_text_frame
        for p in shape.text_frame.paragraphs
    ]
    assert "supply" in lines and "demand" in lines


def test_build_layout_name_is_case_insensitive() -> None:
    written = build_deck(template_bytes(), [{"layout": "title and content", "title": "T"}])
    deck = reopen(written)
    assert deck.slides[0].slide_layout.name == "Title and Content"


def test_build_unknown_layout_falls_back_not_fails() -> None:
    written = build_deck(template_bytes(), [{"layout": "Huawei Master V9", "title": "T"}])
    deck = reopen(written)
    assert len(deck.slides) == 1
    assert deck.slides[0].shapes.title.text == "T"


def test_build_without_layout_uses_default_pick() -> None:
    written = build_deck(template_bytes(), [{"title": "T", "body": ["a"]}])
    deck = reopen(written)
    assert len(deck.slides) == 1
    assert deck.slides[0].shapes.title.text == "T"


def test_build_preserves_template_masters_and_layouts() -> None:
    template = template_bytes()
    expected = len(Presentation(io.BytesIO(template)).slide_layouts)
    deck = reopen(build_deck(template, [{"title": "T"}]))
    assert len(deck.slide_layouts) == expected


def test_build_rejects_unknown_fields() -> None:
    import pytest

    with pytest.raises(ValueError, match="unknown fields"):
        build_deck(template_bytes(), [{"title": "T", "index": 1}])


def test_endpoint_build_roundtrip(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/build",
        files={"template": ("master.pptx", template_bytes(), "application/octet-stream")},
        data={"slides": '[{"layout": "Title Slide", "title": "Q4", "notes": "n"}]'},
    )
    assert response.status_code == 200
    assert response.headers["X-Office-Slide-Count"] == "1"
    assert "X-Office-Doc-SHA256" in response.headers
    deck = reopen(response.content)
    assert len(deck.slides) == 1
    assert deck.slides[0].shapes.title.text == "Q4"


def test_endpoint_build_envelope_mode(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/build",
        files={"template": ("master.pptx", template_bytes(), "application/octet-stream")},
        data={"slides": '[{"title": "T"}]', "artifact_mode": "index+preview"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["artifact"]["kind"] == "pptx"
    assert body["artifact"]["name"] == "master.pptx"


def test_endpoint_build_slides_not_json_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/build",
        files={"template": ("master.pptx", template_bytes(), "application/octet-stream")},
        data={"slides": "{broken"},
    )
    assert response.status_code == 422


def test_endpoint_build_bad_template_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/build",
        files={"template": ("broken.pptx", b"PK\x00\x00not a package", "application/octet-stream")},
        data={"slides": "[]"},
    )
    assert response.status_code == 422


def test_endpoint_build_requires_template(client: TestClient) -> None:
    response = client.post("/v1/pptx/build", data={"slides": "[]"})
    assert response.status_code == 422


def test_endpoint_build_cjk_filename_is_rfc5987_not_500(client: TestClient) -> None:
    # Issue #97: a CJK filename used to 500 the ASGI response (latin-1
    # header encode) after the deck was fully built.
    from urllib.parse import quote

    name = "华为风格PPT模板-官方母版与组件库.pptx"
    response = client.post(
        "/v1/pptx/build",
        files={"template": (name, template_bytes(), "application/octet-stream")},
        data={"slides": '[{"title": "T"}]'},
    )
    assert response.status_code == 200
    disposition = response.headers["Content-Disposition"]
    assert f"filename*=UTF-8''{quote(name, safe='')}" in disposition
    assert 'filename="deck.pptx"' in disposition


def test_endpoint_build_ascii_filename_stays_plain(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/build",
        files={"template": ("master.pptx", template_bytes(), "application/octet-stream")},
        data={"slides": "[]"},
    )
    assert response.headers["Content-Disposition"] == 'attachment; filename="master.pptx"'
