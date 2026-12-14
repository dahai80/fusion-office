# Deterministic DeckAST -> PPTX renderer (spec Stage 3). Upstream agents
# never send coordinates; every rectangle below is fixed geometry driven by
# the theme tokens, with auto-shrink font scaling inside the solver.
from __future__ import annotations

import io
import logging

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Emu, Inches, Pt

from .deck_ast import THEME_PALETTE, DeckAST, SlideNode

log = logging.getLogger("office_api.deck_render")

SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5
MARGIN_IN = 0.6


def _overlap_diags(boxes: list[tuple], slide_id: str, page: int) -> list[dict]:
    # Pairwise intersection area > 0 between non-background boxes is a hard
    # error (spec: E_RENDER_OVERLAP blocks pass-through).
    out: list[dict] = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            ox = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
            oy = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
            if ox > 0 and oy > 0:
                out.append({
                    "code": "E_RENDER_OVERLAP",
                    "severity": "error",
                    "slide_id": slide_id,
                    "page_index": page,
                    "json_path": "$.body",
                    "actual": round(ox * oy, 2),
                    "limit": 0,
                    "message": f"bounding boxes {i} and {j} intersect by {ox * oy:.2f} sq in",
                    "fix_hint": "Reduce content or switch layout kind for this page",
                })
    return out


def _font_pt(text_len: int, budget: int, base_pt: float, min_pt: float, auto_shrink: bool) -> tuple[float, dict | None]:
    # Deterministic font ladder: over-budget text scales down proportionally
    # until min_pt; below the floor the page needs copy edits, not rendering.
    if text_len <= budget or not auto_shrink:
        return base_pt, None
    scale = budget / text_len
    pt = max(min_pt, base_pt * scale)
    if pt <= min_pt + 1e-9 and base_pt * scale < min_pt - 1e-9:
        diag = {
            "code": "E_FONT_BELOW_FLOOR",
            "severity": "error",
            "json_path": "$.body",
            "actual": round(base_pt * scale, 1),
            "limit": min_pt,
            "message": f"text needs {base_pt * scale:.1f}pt, below floor {min_pt}pt",
            "fix_hint": "Compress the copy; auto-shrink cannot rescue this page",
        }
        return min_pt, diag
    return pt, None


def _set_bg(slide, hex_rgb: str) -> None:
    slide.background.fill.solid()
    from pptx.dml.color import RGBColor
    slide.background.fill.fore_color.rgb = RGBColor.from_string(hex_rgb)


def _rgb(hex_rgb: str):
    from pptx.dml.color import RGBColor
    return RGBColor.from_string(hex_rgb)


def _add_text(
    slide, x: float, y: float, w: float, h: float, text: str,
    pt: float, color: str, bold: bool = False, align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP, line_spacing: float = 1.15,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    lines = text.split("\n")
    for li, line in enumerate(lines):
        p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        r.font.size = Pt(pt)
        r.font.bold = bold
        r.font.color.rgb = _rgb(color)
    return box


def _add_rect(slide, x, y, w, h, fill: str, line: str | None = None, rounded: bool = False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = _rgb(fill)
    if line:
        shp.line.color.rgb = _rgb(line)
        shp.line.width = Pt(0.75)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def _chrome(slide, slide_node: SlideNode, pal: dict, title_pt: float) -> list[tuple]:
    boxes = []
    if slide_node.kicker:
        _add_text(slide, MARGIN_IN, 0.42, 8.0, 0.32, slide_node.kicker, 12, pal["muted"])
        boxes.append((MARGIN_IN, 0.42, 8.0, 0.32))
    _add_text(slide, MARGIN_IN, 0.82, SLIDE_W_IN - 2 * MARGIN_IN, 0.72, slide_node.title, title_pt, pal["text"], bold=True)
    boxes.append((MARGIN_IN, 0.82, SLIDE_W_IN - 2 * MARGIN_IN, 0.72))
    if slide_node.takeaway:
        _add_rect(slide, MARGIN_IN, 6.78, SLIDE_W_IN - 2 * MARGIN_IN, 0.5, pal["panel"], rounded=True)
        _add_text(slide, MARGIN_IN + 0.14, 6.86, SLIDE_W_IN - 2 * MARGIN_IN - 0.28, 0.34,
                  slide_node.takeaway, 14, pal["accent"], bold=True)
        boxes.append((MARGIN_IN, 6.78, SLIDE_W_IN - 2 * MARGIN_IN, 0.5))
    return boxes


def _render_cover(slide, body, slide_node: SlideNode, pal: dict, meta, boxes: list) -> None:
    _add_text(slide, 1.0, 2.55, 11.33, 1.3, slide_node.title, 34, pal["text"], bold=True, align=PP_ALIGN.CENTER)
    boxes.append((1.0, 2.55, 11.33, 1.3))
    if meta.subtitle:
        _add_text(slide, 1.0, 4.0, 11.33, 0.5, meta.subtitle, 16, pal["muted"], align=PP_ALIGN.CENTER)
        boxes.append((1.0, 4.0, 11.33, 0.5))
    x = 4.17
    for badge in body.badges[:3]:
        _add_rect(slide, x, 4.75, 1.6, 0.42, pal["panel"], rounded=True)
        _add_text(slide, x, 4.82, 1.6, 0.3, badge, 12, pal["accent"], align=PP_ALIGN.CENTER)
        x += 1.7


def _render_section_divider(slide, body, slide_node: SlideNode, pal: dict, meta, boxes: list) -> None:
    _add_text(slide, 1.0, 2.2, 3.2, 1.6, body.section_index, 72, pal["accent"], bold=True)
    boxes.append((1.0, 2.2, 3.2, 1.6))
    _add_text(slide, 4.6, 2.5, 7.6, 1.4, body.framing_question, 22, pal["text"], bold=True)
    boxes.append((4.6, 2.5, 7.6, 1.4))


def _render_kpi_grid(slide, body, slide_node: SlideNode, pal: dict, meta, boxes: list) -> None:
    n = len(body.cards)
    gap = 0.25
    w = (SLIDE_W_IN - 2 * MARGIN_IN - (n - 1) * gap) / n
    y, h = 2.1, 3.9
    for i, card in enumerate(body.cards):
        x = MARGIN_IN + i * (w + gap)
        _add_rect(slide, x, y, w, h, pal["panel"], rounded=True)
        color = pal["warn"] if card.sentiment == "negative" else pal["accent"]
        _add_text(slide, x + 0.2, y + 0.35, w - 0.4, 0.8, card.value, 36, color, bold=True)
        _add_text(slide, x + 0.2, y + 1.3, w - 0.4, 0.4, card.label, 15, pal["text"], bold=True)
        if card.delta:
            _add_text(slide, x + 0.2, y + 1.75, w - 0.4, 0.35, card.delta, 12, color)
        _add_text(slide, x + 0.2, y + 2.3, w - 0.4, 1.3, card.detail, 12, pal["muted"])
        boxes.append((x, y, w, h))


def _render_comparison_matrix(slide, body, slide_node: SlideNode, pal: dict, meta, boxes: list) -> None:
    n_rows = len(body.rows) + 1
    n_cols = len(body.columns)
    gfx = slide.shapes.add_table(n_rows, n_cols, Inches(MARGIN_IN), Inches(1.9), Inches(SLIDE_W_IN - 2 * MARGIN_IN), Inches(0.5 + 0.62 * len(body.rows)))
    table = gfx.table
    for ci, col in enumerate(body.columns):
        cell = table.cell(0, ci)
        cell.text = col.header
        p = cell.text_frame.paragraphs[0]
        p.runs[0].font.size = Pt(14)
        p.runs[0].font.bold = True
        p.runs[0].font.color.rgb = _rgb("FFFFFF")
        if col.highlight:
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(pal["accent"])
        else:
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(pal["panel"])
    for ri, row in enumerate(body.rows, start=1):
        for ci, col in enumerate(body.columns):
            val = row.get(col.key, "")
            cell = table.cell(ri, ci)
            cell.text = val
            p = cell.text_frame.paragraphs[0]
            if p.runs:
                p.runs[0].font.size = Pt(12)
                p.runs[0].font.color.rgb = _rgb(pal["text"])
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(pal["bg"]) if ri % 2 else _rgb(pal["panel"])
    if body.footnote:
        fy = 2.6 + 0.62 * len(body.rows)
        _add_text(slide, MARGIN_IN, fy, SLIDE_W_IN - 2 * MARGIN_IN, 0.3, body.footnote, 10, pal["muted"])
    boxes.append((MARGIN_IN, 1.9, SLIDE_W_IN - 2 * MARGIN_IN, 0.5 + 0.62 * len(body.rows)))


def _render_timeline(slide, body, slide_node: SlideNode, pal: dict, meta, boxes: list) -> None:
    n = len(body.milestones)
    y = 3.9
    x0, x1 = 1.0, SLIDE_W_IN - 1.0
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x0), Inches(y), Inches(x1), Inches(y))
    line.line.color.rgb = _rgb(pal["muted"])
    line.line.width = Pt(2)
    step = (x1 - x0) / max(n - 1, 1)
    for i, m in enumerate(body.milestones):
        cx = x0 + i * step
        dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - 0.09), Inches(y - 0.09), Inches(0.18), Inches(0.18))
        dot.fill.solid()
        dot.fill.fore_color.rgb = _rgb(pal["accent"])
        dot.line.fill.background()
        dot.shadow.inherit = False
        above = i % 2 == 0
        ty = y - 1.55 if above else y + 0.35
        _add_text(slide, cx - 1.1, ty, 2.2, 0.32, m.period, 13, pal["accent"], bold=True, align=PP_ALIGN.CENTER)
        _add_text(slide, cx - 1.1, ty + 0.36, 2.2, 0.34, m.headline, 14, pal["text"], bold=True, align=PP_ALIGN.CENTER)
        _add_text(slide, cx - 1.1, ty + 0.74, 2.2, 0.6, m.summary, 11, pal["muted"], align=PP_ALIGN.CENTER)
        boxes.append((cx - 1.1, ty, 2.2, 1.34))


def _render_pane(slide, pane, x, y, w, h, pal, tone_color: str) -> list:
    boxes = [(x, y, w, h)]
    _add_rect(slide, x, y, w, h, pal["panel"], rounded=True)
    _add_text(slide, x + 0.25, y + 0.25, w - 0.5, 0.45, pane.heading, 17, tone_color, bold=True)
    cy = y + 0.9
    for item in (pane.items or [])[:6]:
        _add_text(slide, x + 0.25, cy, w - 0.5, 0.34, item.label, 13, pal["text"], bold=True)
        _add_text(slide, x + 0.25, cy + 0.36, w - 0.5, 0.5, item.detail, 11, pal["muted"])
        cy += 1.0
    if pane.code_block:
        _add_rect(slide, x + 0.25, cy, w - 0.5, h - (cy - y) - 0.25, pal["bg"])
        _add_text(slide, x + 0.4, cy + 0.12, w - 0.8, h - (cy - y) - 0.45, pane.code_block.code, 10, pal["text"])
    return boxes


def _render_two_column(slide, body, slide_node: SlideNode, pal: dict, meta, boxes: list) -> None:
    y, h = 1.85, 4.55
    left_color = pal["warn"] if body.variant == "contrast" else pal["accent"]
    right_color = pal["accent"]
    boxes += _render_pane(slide, body.left, MARGIN_IN, y, 5.92, h, pal, left_color)
    boxes += _render_pane(slide, body.right, 6.82, y, 5.92, h, pal, right_color)


def _render_card_grid(slide, body, slide_node: SlideNode, pal: dict, meta, boxes: list) -> None:
    grid = body.grid
    cols, rows = {"2x2": (2, 2), "1x3": (3, 1), "2x3": (3, 2)}[grid]
    gap = 0.25
    w = (SLIDE_W_IN - 2 * MARGIN_IN - (cols - 1) * gap) / cols
    h = (5.0 - (rows - 1) * gap) / rows
    for i, card in enumerate(body.cards):
        cx, cy = i % cols, i // cols
        x = MARGIN_IN + cx * (w + gap)
        y = 1.85 + cy * (h + gap)
        _add_rect(slide, x, y, w, h, pal["panel"], rounded=True)
        if card.tag:
            _add_text(slide, x + 0.22, y + 0.18, w - 0.44, 0.3, card.tag, 11, pal["accent"], bold=True)
        _add_text(slide, x + 0.22, y + 0.52, w - 0.44, 0.4, card.heading, 15, pal["text"], bold=True)
        pts = "\n".join("- " + p for p in card.points[:3])
        _add_text(slide, x + 0.22, y + 1.0, w - 0.44, h - 1.2, pts, 12, pal["muted"])
        boxes.append((x, y, w, h))


def _render_architecture(slide, body, slide_node: SlideNode, pal: dict, meta, boxes: list) -> None:
    y, h = 1.85, 4.55
    layers = body.layers
    n = len(layers)
    gap = 0.3
    w = (SLIDE_W_IN - 2 * MARGIN_IN - (n - 1) * gap) / n
    centers: dict[str, tuple] = {}
    for li, layer in enumerate(layers):
        x = MARGIN_IN + li * (w + gap)
        _add_text(slide, x, y, w, 0.32, layer.label, 13, pal["muted"], bold=True)
        nodes = layer.nodes
        nh = 0.85
        ngap = 0.22
        total = len(nodes) * nh + (len(nodes) - 1) * ngap
        ny = y + 0.5 + max((4.0 - total) / 2, 0)
        for node in nodes:
            tone = {"primary": pal["accent"], "warn": pal["warn"], "neutral": pal["panel"]}[node.tone]
            fill = tone if node.tone != "neutral" else pal["panel"]
            txt = "FFFFFF" if node.tone != "neutral" else pal["text"]
            _add_rect(slide, x, ny, w, nh, fill, rounded=True)
            _add_text(slide, x + 0.12, ny + 0.14, w - 0.24, 0.34, node.label, 13, txt, bold=True)
            if node.sublabel:
                _add_text(slide, x + 0.12, ny + 0.5, w - 0.24, 0.28, node.sublabel, 10, txt)
            centers[node.id] = (x + w / 2, ny + nh / 2)
            ny += nh + ngap
        boxes.append((x, y, w, h - y + 1.0))
    for edge in body.edges:
        a = centers.get(edge.from_node)
        b = centers.get(edge.to_node)
        if not a or not b:
            continue
        conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(a[0]), Inches(a[1]), Inches(b[0]), Inches(b[1]))
        conn.line.color.rgb = _rgb(pal["muted"])
        conn.line.width = Pt(1.5)
        if edge.style == "dashed":
            from pptx.oxml.ns import qn
            ln = conn.line._get_or_add_ln()
            d = ln.makeelement(qn("a:prstDash"), {"val": "dash"})
            ln.append(d)


def _render_chart_callout(slide, body, slide_node: SlideNode, pal: dict, meta, boxes: list) -> None:
    spec = body.chart
    ctype = {"bar": XL_CHART_TYPE.COLUMN_CLUSTERED, "line": XL_CHART_TYPE.LINE, "scatter": XL_CHART_TYPE.XY_SCATTER}[spec.chart_type]
    data = CategoryChartData()
    data.categories = spec.categories
    for s in spec.series:
        data.add_series(s.name, s.values)
    gfx = slide.shapes.add_chart(ctype, Inches(MARGIN_IN), Inches(1.9), Inches(7.4), Inches(4.5), data)
    chart = gfx.chart
    chart.has_legend = len(spec.series) > 1
    if spec.unit:
        chart.category_axis.axis_title.text_frame.text = spec.unit
    boxes.append((MARGIN_IN, 1.9, 7.4, 4.5))
    x = 8.35
    w = SLIDE_W_IN - MARGIN_IN - x
    for i, ins in enumerate(body.insights[:3]):
        y = 1.9 + i * 1.55
        _add_rect(slide, x, y, w, 1.35, pal["panel"], rounded=True)
        _add_text(slide, x + 0.18, y + 0.16, w - 0.36, 0.34, ins.heading, 14, pal["accent"], bold=True)
        _add_text(slide, x + 0.18, y + 0.58, w - 0.36, 0.65, ins.detail, 11, pal["muted"])
        boxes.append((x, y, w, 1.35))


_RENDERERS = {
    "cover": _render_cover,
    "section_divider": _render_section_divider,
    "kpi_grid": _render_kpi_grid,
    "comparison_matrix": _render_comparison_matrix,
    "timeline": _render_timeline,
    "two_column_split": _render_two_column,
    "card_grid": _render_card_grid,
    "architecture_flow": _render_architecture,
    "chart_callout": _render_chart_callout,
}


def render_deck(ast: DeckAST, auto_shrink: bool = True, min_font_pt: float = 11.0) -> tuple[bytes, list[dict]]:
    pal = dict(THEME_PALETTE[ast.theme.theme_id])
    if ast.theme.accent_hex:
        pal["accent"] = ast.theme.accent_hex.lstrip("#").upper()
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)
    blank = prs.slide_layouts[6]
    diagnostics: list[dict] = []
    for page, slide_node in enumerate(ast.slides, start=1):
        slide = prs.slides.add_slide(blank)
        _set_bg(slide, pal["bg"])
        boxes: list[tuple] = []
        title_len = len(slide_node.title)
        title_pt, diag = _font_pt(title_len, 28, 28.0, min_font_pt, auto_shrink)
        if diag:
            diag.update({"slide_id": slide_node.slide_id, "page_index": page, "json_path": "$.title"})
            diagnostics.append(diag)
        boxes += _chrome(slide, slide_node, pal, title_pt)
        body = slide_node.body
        renderer = _RENDERERS[body.kind]
        renderer(slide, body, slide_node, pal, ast.meta, boxes)
        boxes.append((0.0, 0.0, 0.01, 0.01))
        diagnostics += _overlap_diags(boxes[:-1], slide_node.slide_id, page)
        if slide_node.speaker_notes:
            slide.notes_slide.notes_text_frame.text = slide_node.speaker_notes
    buf = io.BytesIO()
    prs.save(buf)
    data = buf.getvalue()
    log.info("rendered deck %s: %d slides, %d bytes, %d render diagnostics", ast.meta.title, len(ast.slides), len(data), len(diagnostics))
    return data, diagnostics
