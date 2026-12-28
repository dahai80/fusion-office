# Spec-aligned lint rule tests: dimension floors, escalation, edges, widths.
from office_api.deck_ast import DeckAST, SlideNode
from office_api.deck_lint import lint_deck, visual_width


def _deck(slides: list[SlideNode]) -> DeckAST:
    return DeckAST.model_validate({
        "meta": {"title": "lint rules", "language": "zh-CN"},
        "theme": {"theme_id": "tech_dark"},
        "slides": [s.model_dump(by_alias=True) for s in slides],
    })


def _slide(layout: str, body: dict, **extra) -> dict:
    return {"slide_id": extra.pop("slide_id", "s1"), "layout": layout,
            "title": "标题", "body": body, **extra}


def test_visual_width_mixed_script() -> None:
    assert visual_width("ab中文", "zh-CN") == 3.0
    assert visual_width("abcdefghij", "en-US") == 5.5


def test_kpi_card_count_floor() -> None:
    cards = [{"label": "转化率", "value": "42%", "detail": "d" * 8} for _ in range(2)]
    deck = _deck([SlideNode.model_validate(_slide("kpi_grid", {"kind": "kpi_grid", "cards": cards}))])
    assert "E_TABLE_DIM_EXCEEDED" in [d["code"] for d in lint_deck(deck)]


def test_kpi_detail_over_budget_warns() -> None:
    body = {"kind": "kpi_grid", "cards": [
        {"label": "转化率", "value": "42%", "detail": "长" * 37} for _ in range(3)]}
    deck = _deck([SlideNode.model_validate(_slide("kpi_grid", body))])
    ds = [d for d in lint_deck(deck) if d["json_path"].endswith(".detail")]
    assert ds and ds[0]["code"] == "W_CHAR_BUDGET_OVERFLOW"


def test_kpi_detail_extreme_escalates_to_error() -> None:
    body = {"kind": "kpi_grid", "cards": [
        {"label": "转化率", "value": "42%", "detail": "长" * 80} for _ in range(3)]}
    deck = _deck([SlideNode.model_validate(_slide("kpi_grid", body))])
    ds = [d for d in lint_deck(deck) if d["json_path"].endswith(".detail")]
    assert ds and ds[0]["code"] == "E_FONT_BELOW_FLOOR"


def test_timeline_milestone_floor() -> None:
    body = {"kind": "timeline", "milestones": [
        {"period": "Q1", "headline": "启动", "summary": "s" * 10} for _ in range(2)]}
    deck = _deck([SlideNode.model_validate(_slide("timeline", body))])
    assert "E_TABLE_DIM_EXCEEDED" in [d["code"] for d in lint_deck(deck)]


def test_timeline_summary_over_budget() -> None:
    body = {"kind": "timeline", "milestones": [
        {"period": "Q1", "headline": "启动", "summary": "长" * 41} for _ in range(3)]}
    deck = _deck([SlideNode.model_validate(_slide("timeline", body))])
    ds = [d for d in lint_deck(deck) if d["json_path"].endswith(".summary")]
    assert ds and ds[0]["code"] == "W_CHAR_BUDGET_OVERFLOW"


def test_two_column_item_cap() -> None:
    items = [{"label": "项", "detail": "d"} for _ in range(6)]
    body = {"kind": "two_column_split", "variant": "contrast",
            "left": {"heading": "左", "items": items},
            "right": {"heading": "右", "items": [{"label": "a", "detail": "b"}]}}
    deck = _deck([SlideNode.model_validate(_slide("two_column_split", body))])
    assert "E_TABLE_DIM_EXCEEDED" in [d["code"] for d in lint_deck(deck)]


def test_code_block_over_lines_is_font_error() -> None:
    code = "\n".join(f"line_{i} = 1" for i in range(15))
    body = {"kind": "two_column_split", "variant": "balanced",
            "left": {"heading": "左", "items": [], "code_block": {"language": "python", "code": code}},
            "right": {"heading": "右", "items": []}}
    deck = _deck([SlideNode.model_validate(_slide("two_column_split", body))])
    assert "E_FONT_BELOW_FLOOR" in [d["code"] for d in lint_deck(deck)]


def test_chart_values_length_mismatch() -> None:
    body = {"kind": "chart_callout",
            "chart": {"chart_type": "bar", "categories": ["一季度", "二季度", "三季度"],
                      "series": [{"name": "系列", "values": [1, 2]}]},
            "insights": [{"heading": "洞察", "detail": "说明"}]}
    deck = _deck([SlideNode.model_validate(_slide("chart_callout", body))])
    assert "E_SCHEMA_INVALID" in [d["code"] for d in lint_deck(deck)]


def test_arch_edge_dangling_is_schema_error() -> None:
    body = {"kind": "architecture_flow", "direction": "LR",
            "layers": [{"layer_id": "L1", "label": "层",
                        "nodes": [{"id": "n1", "label": "节点"}]}],
            "edges": [{"from": "n1", "to": "ghost"}]}
    deck = _deck([SlideNode.model_validate(_slide("architecture_flow", body))])
    assert "E_SCHEMA_INVALID" in [d["code"] for d in lint_deck(deck)]


def test_arch_long_sublabel_requiring_font_floor_is_error() -> None:
    body = {"kind": "architecture_flow", "direction": "LR",
            "layers": [
                {"layer_id": "L1", "label": "层", "nodes": [{"id": "n1", "label": "节点", "sublabel": "s"}]},
                {"layer_id": "L2", "label": "层", "nodes": [{"id": "n2", "label": "节点"}]},
                {"layer_id": "L3", "label": "层", "nodes": [{"id": "n3", "label": "节点"}]},
                {"layer_id": "L4", "label": "层", "nodes": [{"id": "n4", "label": "节点", "sublabel": "推理引擎/LLM serving 白名单以及网关配额路由和多租户隔离策略" * 3}]},
            ], "edges": []}
    deck = _deck([SlideNode.model_validate(_slide("architecture_flow", body))])
    errors = [d for d in lint_deck(deck) if d["json_path"].endswith(".sublabel")]
    assert errors and errors[0]["code"] == "E_FONT_BELOW_FLOOR"
