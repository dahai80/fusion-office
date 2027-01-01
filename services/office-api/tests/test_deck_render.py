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
    deck = _deck([_slide(lay, body, sid=f"s{i}") for i, (lay, body) in enumerate(decks, 1)])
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


def test_matrix_header_cells_meet_wcag_contrast() -> None:
    # Prod defect (run_395ab72b9928 p04): non-highlight header cells rendered
    # white text on a light surface fill — unreadable. Every header cell must
    # hold WCAG large-text contrast between its font color and its fill.
    import io

    from pptx import Presentation

    from office_api.deck_tokens import THEME_REGISTRY, wcag_contrast

    body = _matrix()
    body["columns"] = [
        {"key": "m", "header": "论文编号"},
        {"key": "v", "header": "撤稿原因", "highlight": True},
        {"key": "e", "header": "核验依据"},
    ]
    body["rows"] = [
        {"m": "R1 arXiv:1005.0280", "v": "重复发表", "e": "行政撤稿 [R1]"},
        {"m": "R2 arXiv:1304.1836", "v": "内容虚构", "e": "撤稿声明 [R2]"},
    ]
    deck = _deck([_slide("comparison_matrix", body)])
    deck = deck.model_copy(update={"theme": deck.theme.model_copy(update={"theme_id": "academic_clean"})})
    data, _diags = render_deck(deck)
    prs = Presentation(io.BytesIO(data))
    table = next(s for s in prs.slides[0].shapes if s.has_table).table
    tok = THEME_REGISTRY["academic_clean"]
    for ci in range(3):
        cell = table.cell(0, ci)
        fill_hex = str(cell.fill.fore_color.rgb)
        run = cell.text_frame.paragraphs[0].runs[0]
        font_hex = str(run.font.color.rgb)
        assert wcag_contrast(font_hex, fill_hex) >= 3.0, f"header col {ci}: {font_hex} on {fill_hex}"
        if ci != 1:
            assert font_hex.upper() == tok.text_primary.upper()


def _seg_hits_rect(p: tuple, q: tuple, rect: tuple, eps: float = 0.03) -> bool:
    # Liang-Barsky: does segment p->q cross the interior of rect (x, y, w, h)?
    x, y, w, h = rect[0] + eps, rect[1] + eps, rect[2] - 2 * eps, rect[3] - 2 * eps
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pval, qval in ((-dx, p[0] - x), (dx, x + w - p[0]), (-dy, p[1] - y), (dy, y + h - p[1])):
        if pval == 0:
            if qval < 0:
                return False
            continue
        t = qval / pval
        if pval < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def test_architecture_edges_never_cross_node_boxes() -> None:
    # Prod defect (run_395ab72b9928 p09): connectors drawn center-to-center
    # strike through node text and cross intermediate boxes on skip-layer
    # edges. No connector segment may pass through any node box interior.
    import io

    from pptx import Presentation
    from pptx.shapes.connector import Connector

    body = _arch()
    body["layers"] = [
        {"layer_id": "L1", "label": "来源采集", "nodes": [
            {"id": "n1", "label": "arXiv 来源池", "sublabel": "8 篇论文"},
            {"id": "n1b", "label": "百科词条", "sublabel": "仅限背景", "tone": "warn"},
        ]},
        {"layer_id": "L2", "label": "准入门槛", "nodes": [
            {"id": "n2", "label": "调研方案先行", "sublabel": "先定核验标准", "tone": "primary"},
            {"id": "n2b", "label": "官方渠道优先", "sublabel": "权威源优先", "tone": "primary"},
        ]},
        {"layer_id": "L3", "label": "逐条核验", "nodes": [
            {"id": "n3", "label": "撤稿状态核查", "sublabel": "7/8 已撤稿", "tone": "warn"},
            {"id": "n3b", "label": "主题相关性匹配", "sublabel": "防主题错配", "tone": "primary"},
        ]},
    ]
    body["edges"] = [
        {"from": "n1", "to": "n3", "label": "入池"},
        {"from": "n1b", "to": "n2b", "style": "dashed", "label": "降级"},
        {"from": "n2b", "to": "n3b"},
    ]
    data, diagnostics = render_deck(_deck([_slide("architecture_flow", body)]))
    assert not [d for d in diagnostics if d["severity"] == "error"]
    prs = Presentation(io.BytesIO(data))
    shapes = list(prs.slides[0].shapes)
    node_boxes = []
    for s in shapes:
        if s.shape_type == 1 and not (s.has_text_frame and s.text_frame.text) and s.top / 914400 < 5.0 and s.height / 914400 > 0.1:
            node_boxes.append((s.left / 914400, s.top / 914400, s.width / 914400, s.height / 914400))
    assert len(node_boxes) == 6
    connectors = [s for s in shapes if isinstance(s, Connector)]
    assert len(connectors) >= 3
    for conn in connectors:
        x0, y0 = conn.left / 914400, conn.top / 914400
        x1, y1 = x0 + conn.width / 914400, y0 + conn.height / 914400
        for rect in node_boxes:
            assert not _seg_hits_rect((x0, y0), (x1, y1), rect), (
                f"connector ({x0:.2f},{y0:.2f})->({x1:.2f},{y1:.2f}) crosses node box {rect}"
            )


def test_all_zero_chart_is_not_rendered_as_real_measurements() -> None:
    body = _chart()
    body["chart"] = {"chart_type": "bar", "categories": ["tokens/s", "TTFT", "P99 延迟", "显存占用"],
                     "series": [{"name": "源池可核验数值", "values": [0, 0, 0, 0]}], "unit": "个"}
    from office_api.deck_lint import lint_deck

    deck = _deck([_slide("chart_callout", body)])
    diagnostics = lint_deck(deck)
    assert any(d["code"] == "E_MISSING_EVIDENCE" for d in diagnostics)


def test_dense_matrix_with_footnote_stays_inside_content_area():
    # 8 rows + footnote previously reached y=6.37in, past the 6.10in safe
    # boundary, producing an E_FONT_BELOW_FLOOR render error that blocked
    # the static gate and failed the pipeline (run_edfd8b21480c).
    body = _matrix()
    body["columns"] = [
        {"key": "m", "header": "代表工作"},
        {"key": "v", "header": "验证机制", "highlight": True},
        {"key": "e", "header": "核验依据"},
    ]
    body["rows"] = [
        {"m": f"工作 {i}", "v": "外部验证器回归", "e": "公开仓库评审记录"} for i in range(1, 9)
    ]
    body["footnote"] = "引自公开论文与可核验原始数据"
    deck = _deck([_slide("comparison_matrix", body)])
    _data, diagnostics = render_deck(deck)
    boundary = [
        d for d in diagnostics
        if d["code"] == "E_FONT_BELOW_FLOOR" and d["severity"] == "error"
        and "below safe boundary" in d.get("message", "")
    ]
    assert boundary == []


def _long_citation_label() -> str:
    return (
        "Zhihai Wang, Zijie Geng, Zhaojie Tu, Jie Wang, Yuxi Qian, Zhexuan Xu, "
        "Ziyan Liu, Siyuan Xu, Zhentao Tang, Shixiong Kai, Mingxuan Yuan, Jianye Hao, Bin Li, Yongdong Zhang"
    )


def test_citation_footer_short_form_never_clips():
    # fusion-office#175: _chrome joined up to 4 full author-list labels into a
    # one-line footer box (CITATION_H = 0.24in at 11pt), so long labels clipped
    # mid-word at the slide edge; the visual QA gate flags that as critical
    # text_truncated and the deck pipeline burned its patch budget on the body.
    import io

    from pptx import Presentation

    slide = _slide(
        "two_column_split",
        {
            "kind": "two_column_split",
            "left": {"heading": "量化数据不可用", "items": [{"label": "文献缺口", "detail": "无成对数值"}]},
            "right": {"heading": "定性结论仍成立", "items": [{"label": "端到端校验", "detail": "以PPA为标准"}]},
        },
        sid="s1",
        citations=[
            {"ref_id": "R1", "label": _long_citation_label(), "url": "https://arxiv.org/abs/2407.15026"},
            {"ref_id": "R8", "label": _long_citation_label(), "url": "https://arxiv.org/abs/2505.09343"},
        ],
    )
    data, _diags = render_deck(_deck([slide]))
    prs = Presentation(io.BytesIO(data))
    footers = [
        sh.text_frame.text
        for sh in prs.slides[0].shapes
        if sh.has_text_frame and sh.text_frame.text.startswith("Sources:")
    ]
    assert len(footers) == 1
    footer = footers[0]
    assert "et al." in footer, f"long labels must render short-form, got: {footer!r}"
    assert _long_citation_label() not in footer
    assert len(footer) <= 160, f"footer exceeds one-line budget ({len(footer)} chars): {footer!r}"


def test_architecture_edge_label_never_overlaps_node_boxes() -> None:
    # fusion-office#177 (run_773f60caea96 p06): a TB architecture with a
    # labeled same-row horizontal edge placed the 0.90in-wide label inside
    # the node rects (VLM defect element_occluded). The label placement must
    # resolve to a box that does not intersect any node box.
    import io

    from pptx import Presentation

    body = {
        "kind": "architecture_flow", "direction": "TB",
        "layers": [
            {"layer_id": "L1", "label": "硬件约束", "nodes": [
                {"id": "n1", "label": "内存容量", "tone": "warn"},
                {"id": "n2", "label": "计算效率", "tone": "warn"},
            ]},
            {"layer_id": "L2", "label": "协同设计", "nodes": [
                {"id": "n4", "label": "MLA 压缩注意力", "sublabel": "压缩注意力状态", "tone": "primary"},
                {"id": "n5", "label": "硬件感知模型设计", "sublabel": "面向架构约束", "tone": "primary"},
            ]},
            {"layer_id": "L3", "label": "验证结果", "nodes": [
                {"id": "n6", "label": "大规模训练", "sublabel": "2048卡H800", "tone": "primary"},
                {"id": "n7", "label": "成本高效推理", "sublabel": "端到端验证", "tone": "primary"},
            ]},
        ],
        "edges": [
            {"from": "n1", "to": "n4", "label": "缓解"},
            {"from": "n2", "to": "n5"},
            {"from": "n4", "to": "n6"},
            {"from": "n5", "to": "n6"},
            {"from": "n6", "to": "n7", "label": "端到端", "style": "dashed"},
        ],
    }
    data, diagnostics = render_deck(_deck([_slide("architecture_flow", body)]))
    assert not [d for d in diagnostics if d["severity"] == "error"]
    prs = Presentation(io.BytesIO(data))
    shapes = list(prs.slides[0].shapes)
    node_boxes = [
        (s.left / 914400, s.top / 914400, s.width / 914400, s.height / 914400)
        for s in shapes
        if s.shape_type == 1 and not (s.has_text_frame and s.text_frame.text)
        and s.top / 914400 < 5.95 and s.height / 914400 > 0.1
    ]
    assert len(node_boxes) == 6, f"expected 6 node rects, got {len(node_boxes)}"
    labels = [
        (s.left / 914400, s.top / 914400, s.width / 914400, s.height / 914400)
        for s in shapes
        if s.has_text_frame and s.text_frame.text in ("缓解", "端到端")
    ]
    assert len(labels) == 2, f"expected 2 edge labels, got {len(labels)}"
    for lx, ly, lw, lh in labels:
        for rx, ry, rw, rh in node_boxes:
            ox = min(lx + lw, rx + rw) - max(lx, rx)
            oy = min(ly + lh, ry + rh) - max(ly, ry)
            assert ox <= 0.02 or oy <= 0.02, (
                f"edge label at ({lx:.2f},{ly:.2f},{lw:.2f}x{lh:.2f}) overlaps node box ({rx:.2f},{ry:.2f},{rw:.2f}x{rh:.2f})"
            )


def test_chart_tick_labels_meet_dark_theme_contrast() -> None:
    # fusion-office#177 (run_773f60caea96 p07): axis tick labels and the axis
    # title kept the python-pptx default near-black font on tech_dark
    # (bg 0F172A); the visual QA gate flagged the page unreadable_contrast.
    import io

    from pptx import Presentation

    data, _diags = render_deck(_deck([_slide("chart_callout", _chart())]))
    prs = Presentation(io.BytesIO(data))
    chart = next(s.chart for s in prs.slides[0].shapes if s.has_chart)
    for axis in (chart.value_axis, chart.category_axis):
        assert str(axis.tick_labels.font.color.rgb) == "CBD5E1", (
            f"tick label color {axis.tick_labels.font.color.rgb} is not the tech_dark text_secondary"
        )
    title_run = chart.category_axis.axis_title.text_frame.paragraphs[0].runs[0]
    assert str(title_run.font.color.rgb) == "CBD5E1", (
        f"axis title color {title_run.font.color.rgb} is not the tech_dark text_secondary"
    )


def test_chart_has_no_autogenerated_title() -> None:
    # Issue #179: python-pptx leaves autoTitleDeleted=0, so single-series
    # charts get an auto title generated from the series name, painted with
    # the default near-black font — unreadable on dark themes. The renderer
    # must delete the auto title explicitly.
    deck = _deck([_slide("chart_callout", _chart())])
    data, _diags = render_deck(deck)
    import io
    import re
    import zipfile

    zf = zipfile.ZipFile(io.BytesIO(data))
    chart_parts = [n for n in zf.namelist() if re.fullmatch(r"ppt/charts/chart\d+\.xml", n)]
    assert chart_parts
    for name in chart_parts:
        xml = zf.read(name).decode("utf-8")
        assert 'autoTitleDeleted val="1"' in xml, f"{name} keeps the auto title (dark-on-dark on dark themes)"


def test_architecture_elbow_route_tb_avoids_intermediate_nodes() -> None:
    # Issue #181: the old TB lane reroute ran its final horizontal segment at
    # the target row center, crossing every node between the lane and the
    # target. The corridor router must return segments that miss all other
    # node boxes (defect: element_occluded on s07_arch_layers).
    from office_api.deck_render import _route_elbow, _segment_hits_box

    a = (4.50, 2.02)
    a_box = (3.55, 1.55, 1.90, 0.95)
    b = (10.25, 4.02)
    b_box = (9.30, 3.55, 1.90, 0.95)
    others = {
        "n2": (3.55, 3.55, 1.90, 0.95),
        "n3": (6.42, 3.55, 1.90, 0.95),
    }
    bboxes = {"n1": a_box, "n4": b_box, **others}
    pts = _route_elbow(a, b, a_box, b_box, bboxes, "TB", 2.40)
    assert len(pts) >= 2
    for p, q in zip(pts, pts[1:]):
        for bb in others.values():
            assert not _segment_hits_box(p, q, bb), f"segment {p}->{q} crosses node box {bb}"


def test_architecture_elbow_route_lr_avoids_intermediate_nodes() -> None:
    from office_api.deck_render import _route_elbow, _segment_hits_box

    a = (2.05, 2.00)
    a_box = (1.60, 1.60, 0.90, 0.80)
    b = (6.05, 5.00)
    b_box = (5.60, 4.60, 0.90, 0.80)
    others = {"mid": (3.40, 4.60, 0.90, 0.80)}
    bboxes = {"a": a_box, "b": b_box, **others}
    pts = _route_elbow(a, b, a_box, b_box, bboxes, "LR", 1.00)
    assert len(pts) >= 2
    for p, q in zip(pts, pts[1:]):
        for bb in others.values():
            assert not _segment_hits_box(p, q, bb), f"segment {p}->{q} crosses node box {bb}"
