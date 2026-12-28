# Renderer structural tests: every layout kind must produce a real slide
# with the expected primitive (table, chart, shapes) and no overlap errors
# on sane input.

from office_api.deck_ast import DeckAST
from office_api.deck_render import render_deck


def _deck(slides: list[dict]) -> DeckAST:
    return DeckAST.model_validate({
        "meta": {"title": "RSI 洞察报告", "language": "zh-CN"},
        "theme": {"theme_id": "tech_dark"},
        "slides": slides,
    })


def _slide(layout: str, body: dict, **extra) -> dict:
    return {"slide_id": extra.pop("sid", "s1"), "layout": layout, "title": "自改进范式正从数据自举转向架构级自修改", "body": body, **extra}


def _matrix() -> dict:
    return {
        "kind": "comparison_matrix",
        "columns": [
            {"key": "m", "header": "代表工作"},
            {"key": "v", "header": "验证机制", "highlight": True},
        ],
        "rows": [
            {"m": "STaR [R1]", "v": "标准答案过滤"},
            {"m": "Self-Rewarding [R2]", "v": "LLM-as-a-Judge"},
        ],
        "footnote": "引自公开论文",
    }


def _kpi() -> dict:
    return {"kind": "kpi_grid", "cards": [
        {"value": "3.4x", "label": "吞吐", "delta": "+42% vs SFT", "detail": "128k 上下文"},
        {"value": "0.81", "label": "胜率", "detail": "盲评"},
        {"value": "11", "label": "论文", "detail": "2022-2025"},
    ]}


def _timeline() -> dict:
    return {"kind": "timeline", "milestones": [
        {"period": "2022", "headline": "STaR", "summary": "数据自举"},
        {"period": "2024", "headline": "Self-Rewarding", "summary": "自奖励"},
        {"period": "2025", "headline": "DGM", "summary": "代码自修改"},
    ]}


def _cards() -> dict:
    return {"kind": "card_grid", "grid": "1x3", "cards": [
        {"tag": "反模式", "heading": "无验证器", "points": ["奖励漂移", "分布坍塌"]},
        {"tag": "推荐", "heading": "外部 Verifier", "points": ["沙箱回归", "人工抽检"]},
        {"tag": "趋势", "heading": "架构自修改", "points": ["DGM", "Gödel Agent"]},
    ]}


def _arch() -> dict:
    return {
        "kind": "architecture_flow", "direction": "LR",
        "layers": [
            {"layer_id": "L1", "label": "入口", "nodes": [{"id": "n1", "label": "对话"}]},
            {"layer_id": "L2", "label": "编排", "nodes": [{"id": "n2", "label": "DAG", "tone": "primary"}]},
            {"layer_id": "L3", "label": "工具", "nodes": [{"id": "n3", "label": "编译器"}]},
        ],
        "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3"}],
    }


def _chart() -> dict:
    return {
        "kind": "chart_callout",
        "chart": {"chart_type": "bar", "categories": ["STaR", "SRM", "DGM"],
                  "series": [{"name": "胜率", "values": [0.62, 0.71, 0.83]}], "unit": "%"},
        "insights": [{"heading": "验证器决定上限", "detail": "沙箱回归拉高 12 个点"}],
    }


def test_compile_all_nine_layouts() -> None:
    decks = [
        ("cover", {"kind": "cover", "badges": ["RSI", "2025"]}),
        ("section_divider", {"kind": "section_divider", "section_index": "01", "framing_question": "自改进会坍塌吗？"}),
        ("kpi_grid", _kpi()),
        ("comparison_matrix", _matrix()),
        ("timeline", _timeline()),
        ("two_column_split", {"kind": "two_column_split", "variant": "contrast",
                              "left": {"heading": "反模式", "items": [{"label": "无验证器", "detail": "漂移"}]},
                              "right": {"heading": "最佳实践", "items": [{"label": "沙箱", "detail": "回归"}]}}),
        ("card_grid", _cards()),
        ("architecture_flow", _arch()),
        ("chart_callout", _chart()),
    ]
    deck = _deck([_slide(l, b, sid=f"s{i}") for i, (l, b) in enumerate(decks, 1)])
    data, diags = render_deck(deck)
    assert data[:2] == b"PK"
    errors = [d for d in diags if d["severity"] == "error"]
    assert errors == []


def test_matrix_produces_native_table() -> None:
    deck = _deck([_slide("comparison_matrix", _matrix())])
    data, _diags = render_deck(deck)
    assert data[:2] == b"PK"
    import io

    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    shapes = list(prs.slides[0].shapes)
    tables = [s for s in shapes if s.has_table]
    assert len(tables) == 1
    assert len(tables[0].table.rows) == 3
    assert len(tables[0].table.columns) == 2


def test_chart_produces_native_chart() -> None:
    deck = _deck([_slide("chart_callout", _chart())])
    data, _diags = render_deck(deck)
    import io

    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    charts = [s for s in prs.slides[0].shapes if s.has_chart]
    assert len(charts) == 1


def test_chart_axis_ids_are_unsigned() -> None:
    # Issue #145: python-pptx's chart XML templates hardcode negative axis
    # ids, but ECMA-376 types c:axId/@val as xs:unsignedInt — the emitted
    # package must carry non-negative ids or the XSD gate fails.
    deck = _deck([_slide("chart_callout", _chart())])
    data, _diags = render_deck(deck)
    import io
    import re
    import zipfile

    zf = zipfile.ZipFile(io.BytesIO(data))
    chart_parts = [n for n in zf.namelist() if re.fullmatch(r"ppt/charts/chart\d+\.xml", n)]
    assert chart_parts
    for name in chart_parts:
        ids = [int(v) for v in re.findall(r'axId val="(-?\d+)"', zf.read(name).decode())]
        assert ids, name
        assert all(v >= 0 for v in ids), f"{name}: negative axId {ids}"


def test_overlap_error_on_forced_collision() -> None:
    from office_api.deck_geometry import BBox, SlideBBoxTracker
    tr = SlideBBoxTracker(slide_id="s1", page_index=1)
    tr.register(BBox(0.0, 0.0, 4.0, 4.0), 12.0)
    tr.register(BBox(1.0, 1.0, 4.0, 4.0), 12.0)
    diags = tr.detect_overlaps()
    assert any(d["code"] == "E_RENDER_OVERLAP" for d in diags)


def test_architecture_long_sublabel_fits_node_without_overflow() -> None:
    body = _arch()
    body["layers"] = [
        {"layer_id": "L1", "label": "查询改写", "nodes": [{"id": "q1", "label": "英文关键词改写", "sublabel": "推理引擎/LLM serving 白名单", "tone": "primary"}]},
        {"layer_id": "L2", "label": "补充采集", "nodes": [
            {"id": "n1", "label": "搜索引擎补采", "sublabel": "中文技术资料入口" * 5},
            {"id": "n2", "label": "部署与量化方案", "sublabel": "博客/对比资料" * 5},
            {"id": "n3", "label": "工程来源核验", "sublabel": "生产部署与运维记录" * 5},
        ]},
        {"layer_id": "L3", "label": "相关性过滤", "nodes": [{"id": "f1", "label": "技术相关性过滤", "sublabel": "逐条核验", "tone": "primary"}]},
        {"layer_id": "L4", "label": "准入校验", "nodes": [{"id": "g1", "label": "量化事实核验", "tone": "primary"}]},
    ]
    body["edges"] = []
    deck = _deck([_slide("architecture_flow", body)])
    data, diagnostics = render_deck(deck)
    assert not [d for d in diagnostics if d["code"] == "E_RENDER_OVERLAP"]
    import io

    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text and not shape.text.isdigit():
                assert (shape.top + shape.height) / 914400 <= 6.10
    boxes = {s.text: s for s in prs.slides[0].shapes if s.has_text_frame}
    sublabel = boxes["推理引擎/LLM serving 白名单"]
    assert sublabel.height / 914400 >= 0.49
    assert sublabel.height / 914400 <= 0.62


def test_text_boxes_use_fixed_geometry_with_text_autofit() -> None:
    from pptx.enum.text import MSO_AUTO_SIZE

    deck = _deck([_slide("architecture_flow", _arch())])
    data, _ = render_deck(deck)
    import io

    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text:
                assert shape.text_frame.auto_size == MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE


def test_top_bottom_architecture_sublabels_stay_in_content_bounds() -> None:
    body = _arch()
    body["direction"] = "TB"
    body["layers"] = [
        {"layer_id": "L1", "label": "检索", "nodes": [
            {"id": "n1", "label": "论文检索", "sublabel": "推理引擎/LLM serving 白名单"},
            {"id": "n2", "label": "网页检索", "sublabel": "工程文档与基准测试"},
        ]},
        {"layer_id": "L2", "label": "校验", "nodes": [
            {"id": "n3", "label": "来源过滤", "sublabel": "剔除导航与辞书页面"},
            {"id": "n4", "label": "证据核验", "sublabel": "量化事实来源可追溯"},
        ]},
    ]
    body["edges"] = []
    data, diagnostics = render_deck(_deck([_slide("architecture_flow", body)]))
    assert not [d for d in diagnostics if d["severity"] == "error"]
    import io

    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    for shape in prs.slides[0].shapes:
        if shape.has_text_frame and shape.text and not shape.text.isdigit():
            assert (shape.top + shape.height) / 914400 <= 6.10


def test_architecture_overflow_is_an_explicit_error() -> None:
    body = _arch()
    body["layers"][1]["nodes"] = [
        {"id": f"n{i}", "label": "工程来源核验", "sublabel": "生产部署与运维记录" * 30}
        for i in range(3)
    ]
    data, diagnostics = render_deck(_deck([_slide("architecture_flow", body)]))
    assert data[:2] == b"PK"
    assert any(d["code"] == "E_FONT_BELOW_FLOOR" for d in diagnostics)


def test_all_zero_chart_is_not_rendered_as_real_measurements() -> None:
    body = _chart()
    body["chart"] = {"chart_type": "bar", "categories": ["tokens/s", "TTFT", "P99 延迟", "显存占用"],
                     "series": [{"name": "源池可核验数值", "values": [0, 0, 0, 0]}], "unit": "个"}
    from office_api.deck_lint import lint_deck

    deck = _deck([_slide("chart_callout", body)])
    diagnostics = lint_deck(deck)
    assert any(d["code"] == "E_MISSING_EVIDENCE" for d in diagnostics)
