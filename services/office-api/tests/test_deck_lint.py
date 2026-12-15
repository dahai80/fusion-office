# Deterministic lint rule tests (spec section three).
from office_api.deck_ast import DeckAST, SlideNode
from office_api.deck_lint import lint_deck


def _deck(slides: list[SlideNode]) -> DeckAST:
    return DeckAST.model_validate({
        "meta": {"title": "lint spec", "language": "zh-CN"},
        "theme": {"theme_id": "tech_dark"},
        "slides": [s.model_dump(by_alias=True) for s in slides],
    })


def _slide(layout: str, body: dict, **extra) -> dict:
    return {"slide_id": extra.pop("slide_id", "s1"), "layout": layout, "title": "标题标题标题标题标题标题标题", "body": body, **extra}


def test_matrix_over_dim_is_error() -> None:
    cols = [{"key": f"k{i}", "header": "列"} for i in range(6)]
    rows = [{f"k{i}": "值" for i in range(6)}]
    deck = _deck([SlideNode.model_validate(_slide("comparison_matrix", {
        "kind": "comparison_matrix", "columns": cols, "rows": rows,
    }))])
    codes = [d["code"] for d in lint_deck(deck)]
    assert "E_TABLE_DIM_EXCEEDED" in codes


def test_long_cell_is_char_budget_warning() -> None:
    cols = [{"key": "k1", "header": "列"}, {"key": "k2", "header": "列"}]
    rows = [{"k1": "长" * 40, "k2": "值"}]
    deck = _deck([SlideNode.model_validate(_slide("comparison_matrix", {
        "kind": "comparison_matrix", "columns": cols, "rows": rows,
    }))])
    ds = [d for d in lint_deck(deck) if d["json_path"].startswith("$.body.rows")]
    assert ds and ds[0]["code"] == "W_CHAR_BUDGET_OVERFLOW"
    assert ds[0]["actual"] == 40 and ds[0]["limit"] == 36


def test_matrix_without_citation_warns() -> None:
    cols = [{"key": "k1", "header": "列"}, {"key": "k2", "header": "列"}]
    rows = [{"k1": "a", "k2": "b"}]
    deck = _deck([SlideNode.model_validate(_slide("comparison_matrix", {
        "kind": "comparison_matrix", "columns": cols, "rows": rows,
    }))])
    codes = [d["code"] for d in lint_deck(deck)]
    assert "W_MISSING_CITATION" in codes


def test_cited_matrix_clean() -> None:
    cols = [{"key": "k1", "header": "列"}, {"key": "k2", "header": "列"}]
    rows = [{"k1": "a", "k2": "b"}]
    deck = _deck([SlideNode.model_validate(_slide("comparison_matrix", {
        "kind": "comparison_matrix", "columns": cols, "rows": rows,
    }, citations=[{"ref_id": "R1", "label": "STaR"}]))])
    assert lint_deck(deck) == []


def test_consecutive_same_layout_warns() -> None:
    kpi = {"kind": "kpi_grid", "cards": [
        {"value": "1", "label": "l", "detail": "d"},
        {"value": "2", "label": "l", "detail": "d"},
        {"value": "3", "label": "l", "detail": "d"},
    ]}
    slides = [
        SlideNode.model_validate(_slide("kpi_grid", kpi, slide_id=f"s{i}",
            citations=[{"ref_id": "R1", "label": "x"}]))
        for i in range(3)
    ]
    deck = _deck(slides)
    codes = [d["code"] for d in lint_deck(deck)]
    assert codes.count("W_CONSECUTIVE_LAYOUT") == 2


def test_arch_over_node_cap_is_error() -> None:
    nodes = [{"id": f"n{i}", "label": "n"} for i in range(13)]
    body = {"kind": "architecture_flow", "direction": "LR",
            "layers": [{"layer_id": "L1", "label": "层", "nodes": nodes}], "edges": []}
    deck = _deck([SlideNode.model_validate(_slide("architecture_flow", body))])
    codes = [d["code"] for d in lint_deck(deck)]
    assert "E_TABLE_DIM_EXCEEDED" in codes
