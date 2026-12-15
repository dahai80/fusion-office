from office_api.deck_geometry import (
    BBox,
    SlideBBoxTracker,
    estimate_wrapped_height_in,
    fit_font_pt,
)


def test_bbox_intersection_and_tolerance():
    a = BBox(1.0, 1.0, 2.0, 1.0)
    b = BBox(3.0, 1.0, 2.0, 1.0)
    assert a.intersection_area(b) == 0.0
    c = BBox(2.8, 1.0, 2.0, 1.0)
    assert abs(a.intersection_area(c) - 0.2) < 1e-9
    d = BBox(2.99, 1.0, 2.0, 1.0)
    assert a.intersection_area(d) == 0.0


def test_estimate_wrapped_height_single_cjk_line():
    h = estimate_wrapped_height_in("四字标题", 12.0, 3.0)
    assert abs(h - (12.0 / 72 * 1.02 * 1.25 + 0.08)) < 1e-6


def test_estimate_wrapped_height_multiline():
    text = "很长" * 30
    h = estimate_wrapped_height_in(text, 12.0, 3.0)
    assert h > 0.5


def test_fit_font_pt_shrinks_in_half_steps():
    pt, _est = fit_font_pt("长" * 120, 2.0, 0.6, start_pt=14.0, min_pt=11.0, auto_shrink=True)
    assert pt >= 11.0
    assert pt < 14.0
    assert abs(pt * 2 - round(pt * 2)) < 1e-9


def test_fit_font_pt_respects_floor_without_shrink():
    pt, _ = fit_font_pt("长" * 500, 2.0, 0.4, start_pt=14.0, min_pt=11.0, auto_shrink=False)
    assert pt == 14.0


def test_tracker_min_font_and_overlap():
    tr = SlideBBoxTracker(slide_id="s02_x", page_index=2, tolerance=0.02)
    tr.register(BBox(1.0, 1.0, 2.0, 2.0), font_pt=12.0)
    tr.register(BBox(1.5, 1.5, 2.0, 2.0), font_pt=14.0)
    diags = tr.detect_overlaps()
    assert len(diags) == 1
    d = diags[0]
    assert d["code"] == "E_RENDER_OVERLAP" and d["severity"] == "error"
    assert d["slide_id"] == "s02_x" and d["page_index"] == 2
    assert d["actual"] > 0 and d["limit"] == 0
    assert tr.min_font_pt == 12.0


def test_tracker_clean_deck():
    tr = SlideBBoxTracker(slide_id="s01", page_index=1, tolerance=0.02)
    tr.register(BBox(0.6, 1.0, 2.0, 1.0), font_pt=24.0)
    assert tr.detect_overlaps() == []
    assert tr.min_font_pt == 24.0
