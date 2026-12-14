# Deterministic deck linter (spec section three): turns layout aesthetics
# into countable rules so upstream agents get actionable fix targets
# instead of a blind "looks bad".
from __future__ import annotations

import logging

from .deck_ast import LAYOUT_BUDGETS, DeckAST, SlideNode

log = logging.getLogger("office_api.deck_lint")


def _diag(
    code: str, severity: str, slide, page: int, json_path: str,
    actual, limit, message: str, fix_hint: str,
) -> dict:
    return {
        "code": code,
        "severity": severity,
        "slide_id": slide.slide_id,
        "page_index": page,
        "json_path": json_path,
        "actual": actual,
        "limit": limit,
        "message": message,
        "fix_hint": fix_hint,
    }


def lint_deck(ast: DeckAST, require_citations: list[str] | None = None) -> list[dict]:
    require_citations = require_citations or ["comparison_matrix", "kpi_grid", "chart_callout"]
    out: list[dict] = []
    b = LAYOUT_BUDGETS
    prev_layout: str | None = None
    run_len = 1
    for page, slide in enumerate(ast.slides, start=1):
        title_n = len(slide.title)
        if title_n > b["common"]["max_title_chars_zh"]:
            out.append(_diag(
                "W_CHAR_BUDGET_OVERFLOW", "warning", slide, page, "$.title",
                title_n, b["common"]["max_title_chars_zh"],
                f"Title has {title_n} chars, budget {b['common']['max_title_chars_zh']}",
                "Compress to an action title within budget or split the page",
            ))
        if slide.takeaway and len(slide.takeaway) > b["common"]["max_takeaway_chars_zh"]:
            out.append(_diag(
                "W_CHAR_BUDGET_OVERFLOW", "warning", slide, page, "$.takeaway",
                len(slide.takeaway), b["common"]["max_takeaway_chars_zh"],
                f"Takeaway has {len(slide.takeaway)} chars over budget",
                "Compress the takeaway to one line",
            ))
        body = slide.body
        kind = body.kind
        if kind == "comparison_matrix":
            for ri, row in enumerate(body.rows):
                for key, cell in row.items():
                    if len(cell) > b["comparison_matrix"]["max_cell_chars_zh"]:
                        out.append(_diag(
                            "W_CHAR_BUDGET_OVERFLOW", "warning", slide, page,
                            f"$.body.rows[{ri}].{key}", len(cell),
                            b["comparison_matrix"]["max_cell_chars_zh"],
                            f"Cell has {len(cell)} chars over budget",
                            "Compress cell text or split detail into takeaway",
                        ))
            if len(body.columns) > b["comparison_matrix"]["max_columns"] or len(body.rows) > b["comparison_matrix"]["max_rows"]:
                out.append(_diag(
                    "E_TABLE_DIM_EXCEEDED", "error", slide, page, "$.body",
                    f"{len(body.columns)}x{len(body.rows)}",
                    "5x6",
                    "Matrix exceeds 5 columns or 6 rows",
                    "Split the matrix into two pages",
                ))
        elif kind == "card_grid":
            for ci, card in enumerate(body.cards):
                for pi, point in enumerate(card.points):
                    if len(point) > b["card_grid"]["max_point_chars_zh"]:
                        out.append(_diag(
                            "W_CHAR_BUDGET_OVERFLOW", "warning", slide, page,
                            f"$.body.cards[{ci}].points[{pi}]", len(point),
                            b["card_grid"]["max_point_chars_zh"],
                            f"Point has {len(point)} chars over budget",
                            "Compress the point to one line",
                        ))
        elif kind == "architecture_flow":
            n_nodes = sum(len(layer.nodes) for layer in body.layers)
            if len(body.layers) > b["architecture_flow"]["max_layers"] or n_nodes > b["architecture_flow"]["max_nodes"]:
                out.append(_diag(
                    "E_TABLE_DIM_EXCEEDED", "error", slide, page, "$.body",
                    f"{len(body.layers)} layers / {n_nodes} nodes", "4 layers / 12 nodes",
                    "Architecture diagram exceeds layer or node limits",
                    "Split layers across two pages",
                ))
            for li, layer in enumerate(body.layers):
                for ni, node in enumerate(layer.nodes):
                    if len(node.label) > b["architecture_flow"]["max_node_label_chars_zh"]:
                        out.append(_diag(
                            "W_CHAR_BUDGET_OVERFLOW", "warning", slide, page,
                            f"$.body.layers[{li}].nodes[{ni}].label", len(node.label),
                            b["architecture_flow"]["max_node_label_chars_zh"],
                            f"Node label has {len(node.label)} chars over budget",
                            "Shorten the node label",
                        ))
        if slide.layout in require_citations and not slide.citations:
            out.append(_diag(
                "W_MISSING_CITATION", "warning", slide, page, "$.citations",
                0, None,
                "Data page lacks citations",
                "Attach ref_id citations for every quantitative claim",
            ))
        if prev_layout is not None and slide.layout == prev_layout and kind not in ("cover", "section_divider"):
            run_len += 1
            if run_len >= 2:
                out.append(_diag(
                    "W_CONSECUTIVE_LAYOUT", "warning", slide, page, "$.layout",
                    slide.layout, None,
                    f"Layout {slide.layout} repeats {run_len} pages in a row",
                    "Interleave another layout kind",
                ))
        else:
            run_len = 1
        prev_layout = slide.layout
    log.info("lint deck %s: %d diagnostics", ast.meta.title, len(out))
    return out
