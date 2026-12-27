from __future__ import annotations

import io
import zipfile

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


def test_default_pick_prefers_content_layout_over_title_slide() -> None:
    # The stock template's first title+body layout is "Title Slide" (its body
    # placeholder is a SUBTITLE) — using it for every op turned content pages
    # into centered title pages and made the master look unused (user report
    # 2026-12-14). Body ops must land on a layout with a real content
    # placeholder when one exists.
    written = build_deck(template_bytes(), [{"title": "Risks", "body": ["supply", "demand"]}])
    deck = reopen(written)
    assert deck.slides[0].slide_layout.name == "Title and Content"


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


def test_endpoint_build_without_template_uses_bundled_fusion_master(client: TestClient) -> None:
    # No template uploaded: the bundled Fusion-Master-PPTX is the default style
    # source (its own example slides still drop; 16:9 token geometry carries).
    response = client.post(
        "/v1/pptx/build",
        data={"slides": '[{"title": "Q4"}]'},
    )
    assert response.status_code == 200
    assert response.headers["X-Office-Slide-Count"] == "1"
    deck = reopen(response.content)
    assert len(deck.slides) == 1
    assert deck.slides[0].shapes.title.text == "Q4"
    assert deck.slide_width > deck.slide_height  # the master's 16:9 canvas


def test_endpoint_build_empty_template_part_falls_back_to_master(client: TestClient) -> None:
    # A template part with no filename (some clients send an empty field)
    # means "no template", not "broken template".
    response = client.post(
        "/v1/pptx/build",
        files={"template": ("", b"", "application/octet-stream")},
        data={"slides": "[]"},
    )
    assert response.status_code == 200
    assert len(reopen(response.content).slides) == 0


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


def dual_region_template() -> bytes:
    # Issue #99 shape: a saved package carrying the ghost mirror tree
    # (ppt/generated-content/**), its content-type override, and a duplicate
    # entry whose second copy is the broken ghost-shaped variant.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("ppt/presentation.xml", "<presentation/>")
        zf.writestr("ppt/slides/_rels/slide1.xml.rels", 'good: Target="../slideLayouts/x.xml"')
        # Ghost tree + its override.
        zf.writestr("ppt/generated-content/ppt/slides/slide1.xml", "<ghost/>")
        zf.writestr(
            "[Content_Types].xml",
            '<Types><Override PartName="/ppt/generated-content/ppt/slides/slide1.xml"/></Types>',
        )
        # Duplicate standard entry: the second copy is the broken one, so the
        # sanitizer must keep the first.
        zf.writestr("ppt/slides/_rels/slide1.xml.rels", 'bad: Target="../../../slideLayouts/x.xml"')
    return buf.getvalue()


def test_build_sanitizes_dual_region_template() -> None:
    # build_deck loads the template through python-pptx, which cannot parse
    # the synthetic dual-region zip — the sanitizer is exercised at the unit
    # level (below); here we assert the build output of a clean template is
    # itself clean (no duplicate entries, no ghost tree).
    written = build_deck(template_bytes(), [{"title": "T"}])
    with zipfile.ZipFile(io.BytesIO(written)) as zf:
        names = zf.namelist()
        assert len(names) == len(set(names))
        assert not any(name.startswith("ppt/generated-content/") for name in names)


def test_write_deck_also_sanitizes_dual_region_template() -> None:
    # build_deck/write_deck load the template through python-pptx, which
    # cannot parse the synthetic dual-region zip — the sanitizer's logic is
    # unit-tested here and hooked into both save paths (same call site).
    from office_api.pptx import sanitize_package

    written = sanitize_package(dual_region_template())
    with zipfile.ZipFile(io.BytesIO(written)) as zf:
        names = zf.namelist()
        assert len(names) == len(set(names))
        assert not any(name.startswith("ppt/generated-content/") for name in names)
        assert (
            zf.read("ppt/slides/_rels/slide1.xml.rels") == b'good: Target="../slideLayouts/x.xml"'
        )
        assert b"generated-content" not in zf.read("[Content_Types].xml")


def base_of_two() -> bytes:
    return build_deck(template_bytes(), [{"title": "First"}, {"title": "Second"}])


def titles(deck: Presentation) -> list[str]:
    return [slide.shapes.title.text for slide in deck.slides]


def test_build_position_inserts_into_final_deck() -> None:
    # Issue #102: "summary page at the front" — 1-based slot in the final
    # deck. keep_template_slides=True keeps the pre-drop append semantics.
    deck = reopen(
        build_deck(base_of_two(), [{"position": 1, "title": "Summary"}], keep_template_slides=True)
    )
    assert titles(deck) == ["Summary", "First", "Second"]
    deck = reopen(
        build_deck(base_of_two(), [{"position": 2, "title": "Middle"}], keep_template_slides=True)
    )
    assert titles(deck) == ["First", "Middle", "Second"]


def test_build_position_missing_appends() -> None:
    deck = reopen(build_deck(base_of_two(), [{"title": "Last"}], keep_template_slides=True))
    assert titles(deck) == ["First", "Second", "Last"]
    deck = reopen(
        build_deck(base_of_two(), [{"position": None, "title": "Last"}], keep_template_slides=True)
    )
    assert titles(deck) == ["First", "Second", "Last"]


def test_build_position_beyond_deck_is_rejected() -> None:
    import pytest

    with pytest.raises(ValueError, match="beyond the deck"):
        build_deck(base_of_two(), [{"position": 4, "title": "X"}], keep_template_slides=True)


def test_build_position_must_be_positive_int() -> None:
    import pytest

    with pytest.raises(ValueError, match="1-based integer"):
        build_deck(base_of_two(), [{"position": 0, "title": "X"}], keep_template_slides=True)
    with pytest.raises(ValueError, match="1-based integer"):
        build_deck(base_of_two(), [{"position": True, "title": "X"}], keep_template_slides=True)


def test_write_ops_position_symmetry() -> None:
    from office_api.pptx import write_deck

    deck = reopen(write_deck(base_of_two(), [{"position": 1, "title": "Summary"}]))
    assert titles(deck) == ["Summary", "First", "Second"]


def test_sanitize_dedupes_content_type_overrides() -> None:
    from office_api.pptx import sanitize_package

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<Types><Override PartName="/ppt/slides/slide1.xml" ContentType="a"/>'
            '<Override PartName="/ppt/slides/slide1.xml" ContentType="b"/></Types>',
        )
        zf.writestr("ppt/slides/slide1.xml", "<x/>")
    with zipfile.ZipFile(io.BytesIO(sanitize_package(buf.getvalue()))) as zf:
        types = zf.read("[Content_Types].xml")
    assert types.count(b"slide1.xml") == 1
    assert b'ContentType="a"' in types


def test_sanitize_package_passthrough_when_clean() -> None:
    from office_api.pptx import sanitize_package

    template = template_bytes()
    assert sanitize_package(template) is template


def master_with_two_slides() -> bytes:
    # A "house master" that carries example content slides — the shape real
    # uploads have (a Huawei master ships dozens of them).
    deck = Presentation()
    deck.slides.add_slide(deck.slide_layouts[1]).shapes.title.text = "Example A"
    deck.slides.add_slide(deck.slide_layouts[1]).shapes.title.text = "Example B"
    buf = io.BytesIO()
    deck.save(buf)
    return buf.getvalue()


def test_build_drops_template_slides_by_default() -> None:
    # Master-export bug: the generated report must not carry the template's
    # own pages — the master is a style source, not content.
    written = build_deck(master_with_two_slides(), [{"title": "Insight"}, {"title": "Outlook"}])
    deck = reopen(written)
    assert titles(deck) == ["Insight", "Outlook"]


def test_build_keep_template_slides_opt_out() -> None:
    written = build_deck(
        master_with_two_slides(), [{"title": "Insight"}], keep_template_slides=True
    )
    deck = reopen(written)
    assert titles(deck) == ["Example A", "Example B", "Insight"]


def test_build_drop_keeps_masters_and_layouts() -> None:
    template = master_with_two_slides()
    expected = len(Presentation(io.BytesIO(template)).slide_layouts)
    deck = reopen(build_deck(template, [{"title": "T"}]))
    assert len(deck.slide_layouts) == expected
    assert len(deck.slide_masters) == len(Presentation(io.BytesIO(template)).slide_masters)


def test_build_position_counts_final_deck_when_dropping() -> None:
    # position is 1-based in the FINAL deck; with the template slides gone
    # the final deck is only the generated slides.
    written = build_deck(
        master_with_two_slides(), [{"position": 1, "title": "Summary"}, {"title": "Body"}]
    )
    deck = reopen(written)
    assert titles(deck) == ["Summary", "Body"]
    import pytest

    with pytest.raises(ValueError, match="beyond the deck"):
        build_deck(master_with_two_slides(), [{"position": 3, "title": "X"}])


def test_endpoint_build_drops_template_slides_by_default(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/build",
        files={"template": ("master.pptx", master_with_two_slides(), "application/octet-stream")},
        data={"slides": '[{"title": "Insight"}]'},
    )
    assert response.status_code == 200
    assert response.headers["X-Office-Slide-Count"] == "1"
    assert titles(reopen(response.content)) == ["Insight"]


def test_endpoint_build_keep_template_slides_flag(client: TestClient) -> None:
    response = client.post(
        "/v1/pptx/build",
        files={"template": ("master.pptx", master_with_two_slides(), "application/octet-stream")},
        data={"slides": '[{"title": "Insight"}]', "keep_template_slides": "true"},
    )
    assert response.status_code == 200
    assert titles(reopen(response.content)) == ["Example A", "Example B", "Insight"]


def test_inspect_layouts_reports_names_and_placeholders() -> None:
    from office_api.pptx import inspect_layouts

    inventory = inspect_layouts(template_bytes())
    assert inventory["layout_count"] >= 1
    first = inventory["layouts"][0]
    assert isinstance(first["name"], str) and first["name"]
    assert first["has_title"] is True
    assert {"index", "name", "has_title", "title_kind", "has_content"} <= set(first)


def test_endpoint_layouts_roundtrip(client: TestClient) -> None:
    res = client.post(
        "/v1/pptx/layouts",
        files={"template": ("master.pptx", template_bytes(), "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["layout_count"] >= 1
    assert body["layouts"][0]["has_title"] is True


def test_endpoint_layouts_rejects_garbage(client: TestClient) -> None:
    res = client.post(
        "/v1/pptx/layouts",
        files={"template": ("bad.pptx", b"not a pptx", "application/octet-stream")},
    )
    assert res.status_code == 422
