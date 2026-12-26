# DeckAST v1 model contract tests (architecture/intelligent-office spec section one).
import pytest
from pydantic import ValidationError

from office_api.deck_ast import (
    LAYOUT_BUDGETS,
    DeckAST,
    DeckTheme,
    SlideNode,
)


def _matrix_body() -> dict:
    m = [
        {"key": "method", "header": "代表工作"},
        {"key": "target", "header": "自改对象"},
        {"key": "verifier", "header": "验证机制"},
        {"key": "risk", "header": "收敛瓶颈", "highlight": True},
    ]
    rows = [
        {"method": "STaR [R1]", "target": "推理链数据", "verifier": "标准答案过滤", "risk": "任务边界"},
        {"method": "Self-Rewarding [R2]", "target": "权重", "verifier": "LLM-as-a-Judge", "risk": "奖励漂移"},
        {"method": "DGM [R3]", "target": "代码库", "verifier": "沙箱", "risk": "算力开销大"},
    ]
    return {"kind": "comparison_matrix", "columns": m, "rows": rows}


def _slide(layout: str, body: dict, slide_id: str = "s01") -> dict:
    return {"slide_id": slide_id, "layout": layout, "title": "结论式标题", "body": body}


def test_slide_layout_must_match_body_kind() -> None:
    with pytest.raises(ValidationError):
        SlideNode.model_validate(_slide("cover", {"kind": "kpi_grid", "cards": [
            {"value": "3.4x", "label": "吞吐", "detail": "对比 SFT"}
        ]}))


def test_slide_layout_matches_body_kind_passes() -> None:
    slide = SlideNode.model_validate(_slide("comparison_matrix", _matrix_body()))
    assert slide.body.kind == "comparison_matrix"
    assert slide.citations == []


def test_deck_rejects_duplicate_slide_ids() -> None:
    s = _slide("comparison_matrix", _matrix_body())
    payload = {
        "meta": {"title": "RSI 洞察报告", "language": "zh-CN"},
        "theme": {"theme_id": "tech_dark"},
        "slides": [s, s],
    }
    with pytest.raises(ValidationError):
        DeckAST.model_validate(payload)


def test_body_ignores_unknown_fields() -> None:
    # integration acceptance 2026-12-26: upstream producers on the canonical
    # contracts (SlideNode extra=allow) legitimately emit extended body fields
    # (e.g. CoverBody.subtitle from the studio editor role). The compiler owns
    # geometry, so unknown fields are dropped, not a hard 422 on the whole deck.
    body = _matrix_body()
    body["bogus_field"] = 1
    slide = SlideNode.model_validate(_slide("comparison_matrix", body))
    assert not hasattr(slide.body, "bogus_field")


def test_theme_rejects_low_contrast_accent() -> None:
    # tech_dark bg is near-black; a dark accent fails WCAG AA against it.
    with pytest.raises(ValidationError):
        DeckTheme.model_validate({"theme_id": "tech_dark", "accent_hex": "#111111"})
    ok = DeckTheme.model_validate({"theme_id": "tech_dark", "accent_hex": "#FF7A00"})
    assert ok.accent_hex == "#FF7A00"


def test_budgets_match_spec_values() -> None:
    assert LAYOUT_BUDGETS["common"]["max_title_chars_zh"] == 28
    assert LAYOUT_BUDGETS["common"]["max_takeaway_chars_zh"] == 52
    assert LAYOUT_BUDGETS["common"]["max_consecutive_same_layout"] == 1
    assert LAYOUT_BUDGETS["comparison_matrix"]["max_columns"] == 5
    assert LAYOUT_BUDGETS["comparison_matrix"]["max_rows"] == 6
    assert LAYOUT_BUDGETS["comparison_matrix"]["max_cell_chars_zh"] == 36
    assert LAYOUT_BUDGETS["card_grid"]["max_cards"] == 6
    assert LAYOUT_BUDGETS["card_grid"]["max_points_per_card"] == 3
    assert LAYOUT_BUDGETS["architecture_flow"]["max_layers"] == 4
    assert LAYOUT_BUDGETS["architecture_flow"]["max_nodes"] == 12
