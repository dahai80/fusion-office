#!/usr/bin/env python3
"""Generate the 20 deterministic golden deck ASTs for the compliance gate.

Four classes, five decks each: simple, complex (tables/charts),
master-template-applied, and patched. Written to
tests/fixtures/golden_decks/*.json; tests compile and validate them.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "golden_decks"


def _cover(n: int) -> dict:
    return {
        "slide_id": f"cover{n}", "layout": "cover",
        "title": f"Golden Deck {n}: Compliance Gate",
        "kicker": "fusion-office", "takeaway": "Deterministic compile output",
        "citations": [{"ref_id": "R1", "label": "ECMA-376 5th ed."}],
        "body": {"kind": "cover", "badges": ["issue #145"]},
    }


def _card_grid(sid: str, n: int) -> dict:
    return {
        "slide_id": sid, "layout": "card_grid",
        "title": f"Card grid {n}", "citations": [{"ref_id": "R1", "label": "spec"}],
        "body": {
            "kind": "card_grid", "grid": "1x3",
            "cards": [
                {"heading": f"Point {i}", "points": [f"detail {i}.{j}" for j in range(2)]}
                for i in range(1, 4)
            ],
        },
    }


def _matrix(sid: str, n: int) -> dict:
    return {
        "slide_id": sid, "layout": "comparison_matrix",
        "title": f"Matrix {n}", "citations": [{"ref_id": "R1", "label": "spec"}],
        "body": {
            "kind": "comparison_matrix",
            "columns": [{"key": "m", "header": "Approach"}, {"key": "v", "header": "Verdict", "highlight": True}],
            "rows": [{"m": "STaR", "v": "filter"}, {"m": "SRM", "v": "judge"}, {"m": "ReST", "v": "loop"}],
            "footnote": f"sample {n}",
        },
    }


def _chart(sid: str, n: int) -> dict:
    return {
        "slide_id": sid, "layout": "chart_callout",
        "title": f"Chart {n}", "citations": [{"ref_id": "R1", "label": "spec"}],
        "body": {
            "kind": "chart_callout",
            "chart": {
                "chart_type": "bar", "categories": ["Q1", "Q2", "Q3", "Q4"],
                "series": [{"name": "tok/s", "values": [12.5, 14.0, 13.2, 15.8]}],
                "unit": "tok/s",
            },
            "insights": [{"heading": "Uptrend", "detail": "Q4 leads the four quarters"}],
        },
    }


def _kpi(sid: str, n: int) -> dict:
    return {
        "slide_id": sid, "layout": "kpi_grid",
        "title": f"KPI {n}", "citations": [{"ref_id": "R1", "label": "spec"}],
        "body": {
            "kind": "kpi_grid",
            "cards": [
                {"value": f"{n}x", "label": "throughput", "delta": "+12%", "sentiment": "positive", "detail": "measured"},
                {"value": f"{n * 10}ms", "label": "latency", "sentiment": "neutral", "detail": "p50"},
            ],
        },
    }


def _timeline(sid: str, n: int) -> dict:
    return {
        "slide_id": sid, "layout": "timeline",
        "title": f"Timeline {n}", "citations": [{"ref_id": "R1", "label": "spec"}],
        "body": {
            "kind": "timeline",
            "milestones": [
                {"period": f"2026-0{i}", "headline": f"Milestone {i}", "summary": f"step {i}"}
                for i in range(1, 4)
            ],
        },
    }


def _two_col(sid: str, n: int) -> dict:
    return {
        "slide_id": sid, "layout": "two_column_split",
        "title": f"Columns {n}", "citations": [{"ref_id": "R1", "label": "spec"}],
        "body": {
            "kind": "two_column_split", "variant": "balanced",
            "left": {"heading": "Pros", "items": [{"label": "fast", "detail": "native"}]},
            "right": {"heading": "Cons", "items": [{"label": "cost", "detail": "memory"}]},
        },
    }


def _arch(sid: str, n: int) -> dict:
    return {
        "slide_id": sid, "layout": "architecture_flow",
        "title": f"Architecture {n}", "citations": [{"ref_id": "R1", "label": "spec"}],
        "body": {
            "kind": "architecture_flow", "direction": "LR",
            "layers": [
                {"layer_id": "l1", "label": "Edge", "nodes": [{"id": "gw", "label": "Gateway"}]},
                {"layer_id": "l2", "label": "Core", "nodes": [{"id": "api", "label": "office-api"}, {"id": "mlx", "label": "fusion-mlx"}]},
            ],
            "edges": [{"from": "gw", "to": "api", "label": "http"}],
        },
    }


def _deck(slides: list[dict]) -> dict:
    return {
        "schema_version": "1.0",
        "meta": {"title": slides[0]["title"], "language": "zh-CN"},
        "theme": {"theme_id": "tech_dark"},
        "slides": slides,
    }


def _simple() -> list[dict]:
    decks = []
    for n in range(1, 6):
        body = [_cover(n), [_card_grid, _two_col, _kpi, _timeline, _arch][n - 1](f"s{n}", n)]
        decks.append(_deck(body))
    return decks


def _complex() -> list[dict]:
    decks = []
    for n in range(1, 6):
        slides = [_cover(n), _matrix(f"m{n}", n), _chart(f"c{n}", n), _kpi(f"k{n}", n)]
        if n % 2 == 0:
            slides.append(_timeline(f"t{n}", n))
        decks.append(_deck(slides))
    return decks


def _patch_specs() -> list[list[dict]]:
    # One op plan per patched deck; applied to the complex base of the same n.
    return [
        [{"op": "delete_slide", "slide_id": "m1"}],
        [{"op": "replace_slide", "slide_id": "m2", "slide": _matrix("m2", 9)}],
        [{"op": "insert_after", "target_slide_id": "c3", "slide": _kpi("k9", 9)}],
        [{"op": "reorder_slides", "slide_ids": ["cover4", "k4", "m4", "c4", "t4"]}],
        [{"op": "delete_slide", "slide_id": "m5"}, {"op": "insert_after", "target_slide_id": "c5", "slide": _chart("c9", 9)}],
    ]


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    count = 0
    for n, deck in enumerate(_simple(), start=1):
        (ROOT / f"golden_{count + 1:02d}_simple_{n}.json").write_text(json.dumps(deck, ensure_ascii=False, indent=2), encoding="utf-8")
        count += 1
    for n, deck in enumerate(_complex(), start=1):
        (ROOT / f"golden_{count + 1:02d}_complex_{n}.json").write_text(json.dumps(deck, ensure_ascii=False, indent=2), encoding="utf-8")
        count += 1
    # Master-template-applied decks reuse the complex slide plans; the
    # template bytes are resolved at test time from templates/.
    for n, deck in enumerate(_complex(), start=1):
        (ROOT / f"golden_{count + 1:02d}_master_{n}.json").write_text(json.dumps(deck, ensure_ascii=False, indent=2), encoding="utf-8")
        count += 1
    for n, (deck, ops) in enumerate(zip(_complex(), _patch_specs()), start=1):
        (ROOT / f"golden_{count + 1:02d}_patched_{n}.json").write_text(
            json.dumps({"ast": deck, "patch_ops": ops}, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        count += 1
    print(f"wrote {count} golden decks to {ROOT}")


if __name__ == "__main__":
    main()
