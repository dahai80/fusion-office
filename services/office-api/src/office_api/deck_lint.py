# Deterministic deck linter (spec section three): turns layout aesthetics
# into countable rules so upstream agents get actionable fix targets
# instead of a blind "looks bad".
from __future__ import annotations

import logging

from .deck_ast import LAYOUT_BUDGETS, DeckAST
from .deck_geometry import estimate_wrapped_height_in
from .deck_tokens import CONTENT_H, CONTENT_W

log = logging.getLogger("office_api.deck_lint")


def visual_width(text: str, language: str = "zh-CN") -> float:
    if language.startswith("zh"):
        return sum(0.5 if ord(c) < 128 else 1.0 for c in text)
    return round(len(text) * 0.55, 2)


def _diag(code, severity, slide, page, json_path, actual, limit, message, fix_hint):
    return {
        "code": code, "severity": severity, "slide_id": slide.slide_id,
        "page_index": page, "json_path": json_path, "actual": actual,
        "limit": limit, "message": message, "fix_hint": fix_hint,
    }


def _budget_diag(slide, page, path, actual, limit, message, fix_hint):
    # Spec escalation: over limit x1.6 is a hard font-floor error, else warning.
    if limit and actual > limit * 1.6:
        return _diag("E_FONT_BELOW_FLOOR", "error", slide, page, path, actual, limit, message, fix_hint)
    return _diag("W_CHAR_BUDGET_OVERFLOW", "warning", slide, page, path, actual, limit, message, fix_hint)


def _lint_kpi(body, slide, page, out):
    b = LAYOUT_BUDGETS["kpi_grid"]
    n = len(body.cards)
    if n < b["min_cards"] or n > b["max_cards"]:
        out.append(_diag("E_TABLE_DIM_EXCEEDED", "error", slide, page, "$.body",
            n, f"{b['min_cards']}-{b['max_cards']}",
            f"KPI grid needs 3-4 cards, got {n}",
            "Regroup metrics into 3-4 cards or split the page"))
    for ci, card in enumerate(body.cards):
        if len(card.detail) > b["max_detail_chars_zh"]:
            out.append(_budget_diag(slide, page, f"$.body.cards[{ci}].detail",
                len(card.detail), b["max_detail_chars_zh"],
                f"Card detail {len(card.detail)} chars over budget {b['max_detail_chars_zh']}",
                "Compress the detail line"))


def _lint_timeline(body, slide, page, out):
    b = LAYOUT_BUDGETS["timeline"]
    n = len(body.milestones)
    if n < b["min_milestones"] or n > b["max_milestones"]:
        out.append(_diag("E_TABLE_DIM_EXCEEDED", "error", slide, page, "$.body",
            n, f"{b['min_milestones']}-{b['max_milestones']}",
            f"Timeline needs 3-5 milestones, got {n}",
            "Merge or split milestones to land in range"))
    for mi, m in enumerate(body.milestones):
        if len(m.summary) > b["max_summary_chars_zh"]:
            out.append(_budget_diag(slide, page, f"$.body.milestones[{mi}].summary",
                len(m.summary), b["max_summary_chars_zh"],
                f"Summary {len(m.summary)} chars over budget {b['max_summary_chars_zh']}",
                "Compress the milestone summary"))


def _lint_two_column(body, slide, page, out):
    b = LAYOUT_BUDGETS["two_column_split"]
    for side, pane in (("left", body.left), ("right", body.right)):
        n = len(pane.items)
        if n > b["max_items_per_pane"]:
            out.append(_diag("E_TABLE_DIM_EXCEEDED", "error", slide, page,
                f"$.body.{side}.items", n, b["max_items_per_pane"],
                f"{side} pane has {n} items over {b['max_items_per_pane']}",
                "Trim to 5 items or split the page"))
        if pane.code_block and len(pane.code_block.code.splitlines()) > b["max_code_lines"]:
            out.append(_diag("E_FONT_BELOW_FLOOR", "error", slide, page,
                f"$.body.{side}.code_block", len(pane.code_block.code.splitlines()),
                b["max_code_lines"],
                f"Code block {len(pane.code_block.code.splitlines())} lines over {b['max_code_lines']}",
                "Trim the snippet or split the pane"))


def _lint_chart(body, slide, page, out):
    b = LAYOUT_BUDGETS["chart_callout"]
    if len(body.chart.series) > b["max_series"]:
        out.append(_diag("E_TABLE_DIM_EXCEEDED", "error", slide, page, "$.body.chart",
            len(body.chart.series), b["max_series"],
            f"Chart has {len(body.chart.series)} series over {b['max_series']}",
            "Split into two charts or aggregate"))
    if all(value == 0 for series in body.chart.series for value in series.values):
        out.append(_diag("E_MISSING_EVIDENCE", "error", slide, page, "$.body.chart",
            0, 1, "Chart contains no non-zero measured values",
            "Remove the chart and use an explicit data-unavailable callout"))
    for si, s in enumerate(body.chart.series):
        if len(s.values) != len(body.chart.categories):
            out.append(_diag("E_SCHEMA_INVALID", "error", slide, page,
                f"$.body.chart.series[{si}].values", len(s.values), len(body.chart.categories),
                f"Series values length {len(s.values)} != categories {len(body.chart.categories)}",
                "Align values length with categories"))


def _lint_arch(body, slide, page, out):
    b = LAYOUT_BUDGETS["architecture_flow"]
    declared = {n.id for layer in body.layers for n in layer.nodes}
    for li, layer in enumerate(body.layers):
        for ni, node in enumerate(body.layers[li].nodes):
            if len(node.label) > b["max_node_label_chars_zh"]:
                out.append(_budget_diag(slide, page, f"$.body.layers[{li}].nodes[{ni}].label",
                    len(node.label), b["max_node_label_chars_zh"],
                    "Node label over budget", "Shorten the node label"))
            if node.sublabel:
                direction = getattr(body, "direction", "LR")
                if direction == "LR":
                    width = (CONTENT_W - (len(body.layers) - 1) * 0.36) / len(body.layers) - 0.24
                    available = min(1.15, 3.0 / max(len(layer.nodes), 1)) - 0.58
                else:
                    node_count = max(len(layer.nodes), 1)
                    width = min(1.9, (CONTENT_W - 1.65 - 0.3 - (node_count - 1) * 0.20) / node_count) - 0.20
                    available = min((CONTENT_H - (len(body.layers) - 1) * 0.26) / len(body.layers), 0.95) - 0.52
                needed = estimate_wrapped_height_in(node.sublabel, 10, width)
                if needed > available:
                    out.append(_diag("E_FONT_BELOW_FLOOR", "error", slide, page,
                        f"$.body.layers[{li}].nodes[{ni}].sublabel", needed, round(available, 4),
                        "Node sublabel needs more height than the node provides",
                        "Shorten the sublabel or use fewer nodes per layer"))
    for ei, edge in enumerate(body.edges):
        for field, attr in (("from", "from_node"), ("to", "to_node")):
            node_id = getattr(edge, attr)
            if node_id not in declared:
                out.append(_diag("E_SCHEMA_INVALID", "error", slide, page,
                    f"$.body.edges[{ei}].{field}", node_id, sorted(declared),
                    f"Edge references undeclared node {node_id!r}",
                    "Declare the node or fix the edge endpoint id"))


def _lint_arch_dim(body, slide, page, out):
    b = LAYOUT_BUDGETS["architecture_flow"]
    n_nodes = sum(len(layer.nodes) for layer in body.layers)
    if len(body.layers) > b["max_layers"] or n_nodes > b["max_nodes"]:
        out.append(_diag("E_TABLE_DIM_EXCEEDED", "error", slide, page, "$.body",
            f"{len(body.layers)} layers / {n_nodes} nodes", "4 layers / 12 nodes",
            "Architecture diagram exceeds layer or node limits",
            "Split layers across two pages"))


def lint_deck(ast: DeckAST, require_citations: list[str] | None = None) -> list[dict]:
    require_citations = require_citations or ["comparison_matrix", "kpi_grid", "chart_callout"]
    out: list[dict] = []
    prev_layout: str | None = None
    run_len = 1
    for page, slide in enumerate(ast.slides, start=1):
        body = slide.body
        kind = body.kind
        _lint_common(slide, page, out)
        dispatch = {"kpi_grid": _lint_kpi, "timeline": _lint_timeline,
                    "two_column_split": _lint_two_column, "chart_callout": _lint_chart,
                    "architecture_flow": _lint_arch_dim}
        if kind in dispatch:
            dispatch[kind](body, slide, page, out)
        if kind == "architecture_flow":
            _lint_arch(body, slide, page, out)
        if kind == "comparison_matrix":
            _lint_matrix(body, slide, page, out)
        elif kind == "card_grid":
            _lint_cards(body, slide, page, out)
        if slide.layout in require_citations and not slide.citations:
            out.append(_diag("W_MISSING_CITATION", "warning", slide, page, "$.citations",
                0, None, "Data page lacks citations",
                "Attach ref_id citations for every quantitative claim"))
        if prev_layout is not None and slide.layout == prev_layout and kind not in ("cover", "section_divider"):
            run_len += 1
            if run_len >= 2:
                out.append(_diag("W_CONSECUTIVE_LAYOUT", "warning", slide, page, "$.layout",
                    slide.layout, None, f"Layout {slide.layout} repeats {run_len} pages in a row",
                    "Interleave another layout kind"))
        else:
            run_len = 1
        prev_layout = slide.layout
    log.info("lint deck %s: %d diagnostics", ast.meta.title, len(out))
    return out


def _lint_common(slide, page, out):
    b = LAYOUT_BUDGETS["common"]
    title_n = len(slide.title)
    if title_n > b["max_title_chars_zh"]:
        out.append(_budget_diag(slide, page, "$.title", title_n,
            b["max_title_chars_zh"],
            f"Title has {title_n} chars, budget {b['max_title_chars_zh']}",
            "Compress to an action title within budget or split the page"))
    if slide.takeaway and len(slide.takeaway) > b["max_takeaway_chars_zh"]:
        out.append(_budget_diag(slide, page, "$.takeaway", len(slide.takeaway),
            b["max_takeaway_chars_zh"],
            f"Takeaway has {len(slide.takeaway)} chars over budget",
            "Compress the takeaway to one line"))


def _lint_matrix(body, slide, page, out):
    b = LAYOUT_BUDGETS["comparison_matrix"]
    for ri, row in enumerate(body.rows):
        for key, cell in row.items():
            if len(cell) > b["max_cell_chars_zh"]:
                out.append(_budget_diag(slide, page, f"$.body.rows[{ri}].{key}",
                    len(cell), b["max_cell_chars_zh"],
                    f"Cell has {len(cell)} chars over budget",
                    "Compress cell text or split detail into takeaway"))
    if len(body.columns) > b["max_columns"] or len(body.rows) > b["max_rows"]:
        out.append(_diag("E_TABLE_DIM_EXCEEDED", "error", slide, page, "$.body",
            f"{len(body.columns)}x{len(body.rows)}", "5x6",
            "Matrix exceeds 5 columns or 6 rows",
            "Split the matrix into two pages"))


def _lint_cards(body, slide, page, out):
    b = LAYOUT_BUDGETS["card_grid"]
    for ci, card in enumerate(body.cards):
        for pi, point in enumerate(card.points):
            if len(point) > b["max_point_chars_zh"]:
                out.append(_budget_diag(slide, page, f"$.body.cards[{ci}].points[{pi}]",
                    len(point), b["max_point_chars_zh"],
                    f"Point has {len(point)} chars over budget",
                    "Compress the point to one line"))
