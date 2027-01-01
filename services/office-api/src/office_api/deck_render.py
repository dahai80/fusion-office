# Deterministic DeckAST -> PPTX renderer (spec Stage 3). Upstream agents
# never send coordinates; every rectangle below is fixed geometry from the
# token safe-grid, with the geometry solver handling overlap + font fitting.
# Canvas 12.8x7.2in so 150 DPI rasterization is exactly 1920x1080.
from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Inches, Pt

from .deck_ast import DeckAST, SlideNode
from .deck_geometry import BBox, SlideBBoxTracker, estimate_wrapped_height_in, fit_font_pt
from .deck_tokens import (
    CITATION_H,
    CITATION_TOP,
    CONTENT_BOTTOM,
    CONTENT_H,
    CONTENT_TOP,
    CONTENT_W,
    DEFAULT_FONT_ZH,
    DIVIDER_Y,
    MARGIN_X,
    SLIDE_H_EMU,
    SLIDE_W_EMU,
    SLIDE_W_IN,
    TAKEAWAY_H,
    TAKEAWAY_TOP,
    THEME_REGISTRY,
    TITLE_TOP,
    ThemeTokens,
)

log = logging.getLogger("office_api.deck_render")

FULL_BLEED_LAYOUTS = {"cover", "section_divider"}


@dataclass
class SlideRenderStats:
    min_rendered_font_pt: float = 12.0
    overlap_pairs: int = 0


def _rgb(hex_rgb: str):
    from pptx.dml.color import RGBColor
    return RGBColor.from_string(hex_rgb)


def _set_bg(slide, hex_rgb: str) -> None:
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = _rgb(hex_rgb)


def _add_text(
    slide, x: float, y: float, w: float, h: float, text: str,
    pt: float, color: str, bold: bool = False, align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP, line_spacing: float = 1.15, font: str | None = None,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for child in list(tf._txBody.bodyPr):
        if child.tag in (qn("a:spAutoFit"), qn("a:normAutofit"), qn("a:noAutofit")):
            tf._txBody.bodyPr.remove(child)
    tf._txBody.bodyPr.append(parse_xml(f'<a:normAutofit {nsdecls("a")}/>'))
    lines = text.split("\n")
    for li, line in enumerate(lines):
        p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        r.font.size = Pt(pt)
        r.font.bold = bold
        r.font.name = font or DEFAULT_FONT_ZH
        r.font.color.rgb = _rgb(color)
    return box


def _add_rect(slide, x, y, w, h, fill: str, line: str | None = None, rounded: bool = False, line_pt: float = 0.75):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = _rgb(fill)
    if line:
        shp.line.color.rgb = _rgb(line)
        shp.line.width = Pt(line_pt)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def _citation_short_label(label: str, url: str) -> str:
    # fusion-office#175: full author-list labels (up to 160 chars) overflow the
    # one-line citation footer and clip mid-word at the slide edge, which the
    # visual QA gate flags as critical text_truncated. Render a deterministic
    # short form instead: first author segment + "et al." + arXiv id. The full
    # label stays in the AST and speaker notes.
    text = (label or "").strip()
    if len(text) > 40:
        head = re.split(r"[,:;]", text, maxsplit=1)[0].strip()
        if head:
            text = f"{head} et al."
    arxiv = ""
    m = re.search(r"arxiv\.org/abs/([A-Za-z0-9.\-]+)", url or "")
    if m and m.group(1) not in text:
        arxiv = f" · arXiv:{m.group(1)}"
    return f"{text}{arxiv}"


def _citation_footer_text(citations: list) -> str:
    budget = 150
    parts: list[str] = []
    refs_dropped: list[str] = []
    used = 0
    for c in citations:
        part = f"[{c.ref_id}] {_citation_short_label(c.label, str(c.url or ''))}"
        add = len(part) + (2 if parts else 0)
        if parts and used + add > budget:
            refs_dropped.append(f"[{c.ref_id}]")
            continue
        parts.append(part)
        used += add
    if refs_dropped:
        parts.append(" ".join(refs_dropped))
    return "  ".join(parts)


def _chrome(slide, slide_node: SlideNode, tok: ThemeTokens, tracker: SlideBBoxTracker, title_pt: float) -> None:
    # Shared page chrome per spec: kicker 11pt accent bold, 24pt action title,
    # divider rule, accent takeaway bar, up to 4 citations, page number.
    if slide_node.kicker:
        _add_text(slide, MARGIN_X, 0.34, CONTENT_W, 0.26, slide_node.kicker, 11, tok.accent, bold=True)
        tracker.register(BBox(MARGIN_X, 0.34, CONTENT_W, 0.26), 11)
    _add_text(slide, MARGIN_X, TITLE_TOP, CONTENT_W, 0.62, slide_node.title, title_pt, tok.text_primary, bold=True)
    tracker.register(BBox(MARGIN_X, TITLE_TOP, CONTENT_W, 0.62), title_pt)
    _add_rect(slide, MARGIN_X, DIVIDER_Y, CONTENT_W, 0.02, tok.border)
    if slide_node.takeaway:
        _add_rect(slide, MARGIN_X, TAKEAWAY_TOP, CONTENT_W, TAKEAWAY_H, tok.accent_soft, line=tok.accent, rounded=True)
        _add_text(slide, MARGIN_X + 0.14, TAKEAWAY_TOP + 0.06, CONTENT_W - 0.28, 0.30,
                  f"核心结论 | {slide_node.takeaway}" if slide_node.takeaway else slide_node.takeaway,
                  12.5, tok.accent, bold=True)
        tracker.register(BBox(MARGIN_X, TAKEAWAY_TOP, CONTENT_W, TAKEAWAY_H), 12.5)
    if slide_node.citations:
        labels = _citation_footer_text(slide_node.citations[:4])
        _add_text(slide, MARGIN_X, CITATION_TOP, CONTENT_W - 0.7, CITATION_H, f"Sources: {labels}", 11, tok.text_muted)
        tracker.register(BBox(MARGIN_X, CITATION_TOP, CONTENT_W - 0.7, CITATION_H), 11)
    page_no = str(tracker.page_index)
    _add_text(slide, SLIDE_W_IN - MARGIN_X - 0.6, CITATION_TOP, 0.6, CITATION_H, page_no, 11, tok.text_muted, align=PP_ALIGN.RIGHT)


def _render_cover(slide, body, slide_node: SlideNode, tok: ThemeTokens, meta, tracker: SlideBBoxTracker) -> None:
    _add_rect(slide, MARGIN_X, 1.7, 0.10, 3.8, tok.accent)
    if slide_node.kicker:
        _add_text(slide, 1.0, 2.30, 9.0, 0.34, slide_node.kicker, 14, tok.accent, bold=True)
        tracker.register(BBox(1.0, 2.30, 9.0, 0.34), 14)
    _add_text(slide, 1.0, 2.72, 10.6, 1.3, slide_node.title, 38, tok.text_primary, bold=True)
    tracker.register(BBox(1.0, 2.72, 10.6, 1.3), 38)
    if meta.subtitle:
        _add_text(slide, 1.0, 4.15, 10.6, 0.5, meta.subtitle, 18, tok.text_muted)
        tracker.register(BBox(1.0, 4.15, 10.6, 0.5), 18)
    x = 1.0
    for badge in body.badges[:3]:
        w = max(1.6, min(2.8, len(badge) * 0.22 + 0.6))
        _add_rect(slide, x, 4.70, w, 0.42, tok.accent_soft, rounded=True)
        _add_text(slide, x, 4.78, w, 0.30, badge, 12, tok.accent, align=PP_ALIGN.CENTER)
        tracker.register(BBox(x, 4.70, w, 0.42), 12)
        x += w + 0.22


def _render_section_divider(slide, body, slide_node: SlideNode, tok: ThemeTokens, meta, tracker: SlideBBoxTracker) -> None:
    _add_text(slide, 1.0, 2.2, 3.2, 1.5, body.section_index, 64, tok.accent, bold=True)
    tracker.register(BBox(1.0, 2.2, 3.2, 1.5), 64)
    _add_text(slide, 4.6, 2.5, 6.8, 1.2, slide_node.title, 32, tok.text_primary, bold=True)
    tracker.register(BBox(4.6, 2.5, 6.8, 1.2), 32)
    _add_text(slide, 4.6, 3.9, 6.8, 0.7, body.framing_question, 16, tok.text_muted)
    tracker.register(BBox(4.6, 3.9, 6.8, 0.7), 16)


def _render_kpi_grid(slide, body, slide_node: SlideNode, tok: ThemeTokens, meta, tracker: SlideBBoxTracker) -> None:
    n = len(body.cards)
    gap = 0.24
    w = (CONTENT_W - (n - 1) * gap) / n
    y, h = CONTENT_TOP + 0.30, 3.85
    for i, card in enumerate(body.cards):
        x = MARGIN_X + i * (w + gap)
        _add_rect(slide, x, y, w, h, tok.surface, rounded=True)
        color = {"positive": tok.positive, "negative": tok.negative}.get(card.sentiment, tok.accent)
        _add_rect(slide, x, y, w, 0.08, color)
        _add_text(slide, x + 0.2, y + 0.35, w - 0.4, 0.8, card.value, 36, color, bold=True)
        _add_text(slide, x + 0.2, y + 1.3, w - 0.4, 0.4, card.label, 15, tok.text_primary, bold=True)
        if card.delta:
            _add_text(slide, x + 0.2, y + 1.75, w - 0.4, 0.35, card.delta, 12.5, color)
        _add_text(slide, x + 0.2, y + 2.3, w - 0.4, 1.3, card.detail, 12.5, tok.text_muted)
        tracker.register(BBox(x, y, w, h), 12.5)


def _render_comparison_matrix(slide, body, slide_node: SlideNode, tok: ThemeTokens, meta, tracker: SlideBBoxTracker) -> None:
    n_rows = len(body.rows) + 1
    n_cols = len(body.columns)
    # Fit the table plus its footnote inside the safe content area: a dense
    # matrix (run_edfd8b21480c had 8 rows + footnote) used to reach 6.37in
    # and trip the E_FONT_BELOW_FLOOR boundary error.
    footnote_h = 0.40 if body.footnote else 0.0
    avail_h = CONTENT_BOTTOM - CONTENT_TOP - footnote_h
    table_h = min(0.52 + 0.5 * len(body.rows), avail_h)
    gfx = slide.shapes.add_table(n_rows, n_cols, Inches(MARGIN_X), Inches(CONTENT_TOP), Inches(CONTENT_W), Inches(table_h))
    table = gfx.table
    row_h = max((table_h - 0.52) / max(len(body.rows), 1), 0.26)
    table.rows[0].height = Inches(0.52)
    for ri in range(1, n_rows):
        table.rows[ri].height = Inches(row_h)
    for ci, col in enumerate(body.columns):
        cell = table.cell(0, ci)
        cell.text = col.header
        p = cell.text_frame.paragraphs[0]
        if p.runs:
            p.runs[0].font.size = Pt(13)
            p.runs[0].font.bold = True
            p.runs[0].font.name = DEFAULT_FONT_ZH
            p.runs[0].font.color.rgb = _rgb(tok.bg if col.highlight else tok.text_primary)
        cell.fill.solid()
        cell.fill.fore_color.rgb = _rgb(tok.accent if col.highlight else tok.surface)
    for ri, row in enumerate(body.rows, start=1):
        for ci, col in enumerate(body.columns):
            val = row.get(col.key, "")
            cell = table.cell(ri, ci)
            cell.text = val
            cell.text_frame._txBody.bodyPr.append(parse_xml(f'<a:normAutofit {nsdecls("a")}/>'))
            p = cell.text_frame.paragraphs[0]
            if p.runs:
                p.runs[0].font.size = Pt(12)
                p.runs[0].font.name = DEFAULT_FONT_ZH
                p.runs[0].font.color.rgb = _rgb(tok.text_primary)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(tok.surface_alt if ri % 2 else tok.bg)
    if body.footnote:
        fy = CONTENT_TOP + table_h + 0.12
        _add_text(slide, MARGIN_X, fy, CONTENT_W, 0.28, body.footnote, 11, tok.text_muted)
        tracker.register(BBox(MARGIN_X, fy, CONTENT_W, 0.28), 11)
    tracker.register(BBox(MARGIN_X, CONTENT_TOP, CONTENT_W, min(table_h, CONTENT_H)), 12)


def _render_timeline(slide, body, slide_node: SlideNode, tok: ThemeTokens, meta, tracker: SlideBBoxTracker) -> None:
    n = len(body.milestones)
    axis_y = CONTENT_TOP + 1.05
    x0, x1 = MARGIN_X + 1.05, SLIDE_W_IN - MARGIN_X - 1.05
    rail = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x0), Inches(axis_y), Inches(x1), Inches(axis_y))
    rail.line.color.rgb = _rgb(tok.accent)
    rail.line.width = Pt(2)
    step = (x1 - x0) / max(n - 1, 1)
    card_h = 2.95
    for i, m in enumerate(body.milestones):
        cx = x0 + i * step
        dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - 0.14), Inches(axis_y - 0.14), Inches(0.28), Inches(0.28))
        dot.fill.solid()
        dot.fill.fore_color.rgb = _rgb(tok.bg)
        dot.line.color.rgb = _rgb(tok.accent)
        dot.line.width = Pt(2.0)
        dot.shadow.inherit = False
        top = axis_y + 0.42
        _add_rect(slide, cx - 1.05, top, 2.1, card_h, tok.surface, rounded=True)
        _add_text(slide, cx - 0.95, top + 0.14, 1.9, 0.34, m.period, 16, tok.accent, bold=True, align=PP_ALIGN.CENTER)
        _add_text(slide, cx - 0.95, top + 0.56, 1.9, 0.36, m.headline, 14, tok.text_primary, bold=True, align=PP_ALIGN.CENTER)
        _add_text(slide, cx - 0.95, top + 1.0, 1.9, 1.0, m.summary, 12, tok.text_muted, align=PP_ALIGN.CENTER)
        tracker.register(BBox(cx - 1.05, top, 2.1, card_h), 12)


def _render_pane(slide, pane, x, y, w, h, tok: ThemeTokens, tone_color: str, tone_bg: str, border: str | None) -> list:
    _add_rect(slide, x, y, w, h, tone_bg, line=border, rounded=True, line_pt=1.25)
    _add_text(slide, x + 0.25, y + 0.18, w - 0.5, 0.50, pane.heading, 14.5, tone_color, bold=True)
    cy = y + 0.82
    for item in (pane.items or [])[:5]:
        _add_text(slide, x + 0.25, cy, w - 0.5, 0.32, f"▪ {item.label}", 12.5, tok.text_primary, bold=True)
        _add_text(slide, x + 0.32, cy + 0.34, w - 0.57, 0.5, item.detail, 12.5, tok.text_muted)
        cy += 0.94
    if pane.code_block:
        ch = y + h - cy - 0.22
        _add_rect(slide, x + 0.25, cy, w - 0.5, max(ch, 0.4), tok.code_bg)
        _add_text(slide, x + 0.4, cy + 0.10, w - 0.8, max(ch - 0.2, 0.2), pane.code_block.code, 11, tok.text_secondary, font="JetBrains Mono")
    return BBox(x, y, w, h)


def _render_two_column(slide, body, slide_node: SlideNode, tok: ThemeTokens, meta, tracker: SlideBBoxTracker) -> None:
    gap = 0.30
    w = (CONTENT_W - gap) / 2
    y, h = CONTENT_TOP, CONTENT_H
    contrast = body.variant == "contrast"
    left_color = tok.negative if contrast else tok.accent
    right_color = tok.positive if contrast else tok.accent
    lb = tok.negative_bg if contrast else tok.surface
    rb = tok.positive_bg if contrast else tok.surface
    border = tok.negative if contrast else None
    tracker.register(_render_pane(slide, body.left, MARGIN_X, y, w, h, tok, left_color, lb, border), 12.5)
    tracker.register(_render_pane(slide, body.right, MARGIN_X + w + gap, y, w, h, tok, right_color, rb, None), 12.5)


def _render_card_grid(slide, body, slide_node: SlideNode, tok: ThemeTokens, meta, tracker: SlideBBoxTracker) -> None:
    cols, rows = {"2x2": (2, 2), "1x3": (3, 1), "2x3": (3, 2)}[body.grid]
    gap_x, gap_y = 0.24, 0.22
    w = (CONTENT_W - (cols - 1) * gap_x) / cols
    h = (CONTENT_H - (rows - 1) * gap_y) / rows
    for i, card in enumerate(body.cards):
        cx, cy = i % cols, i // cols
        x = MARGIN_X + cx * (w + gap_x)
        y = CONTENT_TOP + cy * (h + gap_y)
        _add_rect(slide, x, y, w, h, tok.surface, rounded=True)
        if card.tag:
            _add_text(slide, x + 0.22, y + 0.16, w - 0.44, 0.28, card.tag.upper(), 11, tok.accent, bold=True)
        _add_text(slide, x + 0.22, y + 0.48, w - 0.44, 0.4, card.heading, 14, tok.text_primary, bold=True)
        pts = "\n".join("• " + p for p in card.points[:3])
        _add_text(slide, x + 0.22, y + 0.95, w - 0.44, h - 1.15, pts, 12, tok.text_muted)
        tracker.register(BBox(x, y, w, h), 12)


def _box_exit_point(p: tuple, q: tuple, box: tuple) -> tuple:
    # Segment p->q with p inside box: return where it leaves the box boundary.
    x, y, w, h = box
    dx, dy = q[0] - p[0], q[1] - p[1]
    t_far = 1.0
    if dx > 0:
        t_far = min(t_far, (x + w - p[0]) / dx)
    elif dx < 0:
        t_far = min(t_far, (x - p[0]) / dx)
    if dy > 0:
        t_far = min(t_far, (y + h - p[1]) / dy)
    elif dy < 0:
        t_far = min(t_far, (y - p[1]) / dy)
    return (p[0] + dx * t_far, p[1] + dy * t_far)


def _segment_hits_box(p: tuple, q: tuple, box: tuple, eps: float = 0.03) -> bool:
    # Liang-Barsky interior intersection test.
    x, y, w, h = box[0] + eps, box[1] + eps, box[2] - 2 * eps, box[3] - 2 * eps
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for denom, num in ((-dx, p[0] - x), (dx, x + w - p[0]), (-dy, p[1] - y), (dy, y + h - p[1])):
        if denom == 0:
            if num < 0:
                return False
            continue
        t = num / denom
        if denom < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def _route_elbow(a, b, a_box, b_box, bboxes, direction: str, lane: float) -> list[tuple]:
    # issue #181: the old lane reroute ran its final horizontal/vertical
    # segment at the target row/column center, crossing every intermediate
    # node box (visual defect element_occluded). Search collision-free
    # corridors instead: the direct gap between the two nodes first, then
    # every gap between node bands sorted by distance, then the outer lane
    # as the last resort.
    others = [bb for bb in bboxes.values() if bb != a_box and bb != b_box]
    all_boxes = list(bboxes.values())

    def free(segs: list[tuple]) -> bool:
        return not any(_segment_hits_box(p, q, bb) for p, q in segs for bb in others)

    if direction == "TB":
        def segs(y: float) -> list[tuple]:
            a_exit = a_box[1] + a_box[3] if y > a[1] else a_box[1]
            b_enter = b_box[1] if y < b[1] else b_box[1] + b_box[3]
            return [((a[0], a_exit), (a[0], y)), ((a[0], y), (b[0], y)), ((b[0], y), (b[0], b_enter))]

        if b_box[1] - (a_box[1] + a_box[3]) >= 0.10:
            center = (a_box[1] + a_box[3] + b_box[1]) / 2
        else:
            center = (a[1] + b[1]) / 2
        gaps = sorted({
            (lo[1] + lo[3] + hi[1]) / 2
            for lo in all_boxes for hi in all_boxes
            if hi[1] - (lo[1] + lo[3]) >= 0.10
        }, key=lambda y: abs(y - center))
        candidates = [center] + [y for y in gaps if abs(y - center) > 0.05]
        candidates += [min(bb[1] for bb in all_boxes) - 0.15, max(bb[1] + bb[3] for bb in all_boxes) + 0.15]
        for y in candidates:
            if y <= 0.25:
                continue
            ss = segs(y)
            if free(ss):
                return [ss[0][0], ss[1][0], ss[1][1], ss[2][1]]
        return [(a_box[0], a[1]), (lane, a[1]), (lane, b[1]), (b_box[0], b[1])]

    def segs(x: float) -> list[tuple]:
        a_exit = a_box[0] + a_box[2] if x > a[0] else a_box[0]
        b_enter = b_box[0] if x < b[0] else b_box[0] + b_box[2]
        return [((a_exit, a[1]), (x, a[1])), ((x, a[1]), (x, b[1])), ((x, b[1]), (b_enter, b[1]))]

    if b_box[0] - (a_box[0] + a_box[2]) >= 0.10:
        center = (a_box[0] + a_box[2] + b_box[0]) / 2
    else:
        center = (a[0] + b[0]) / 2
    gaps = sorted({
        (lo[0] + lo[2] + hi[0]) / 2
        for lo in all_boxes for hi in all_boxes
        if hi[0] - (lo[0] + lo[2]) >= 0.10
    }, key=lambda x: abs(x - center))
    candidates = [center] + [x for x in gaps if abs(x - center) > 0.05]
    candidates += [min(bb[0] for bb in all_boxes) - 0.15, max(bb[0] + bb[2] for bb in all_boxes) + 0.15]
    for x in candidates:
        if x <= 0.25:
            continue
        ss = segs(x)
        if free(ss):
            return [ss[0][0], ss[1][0], ss[1][1], ss[2][1]]
    return [(a[0], a_box[1]), (a[0], lane), (b[0], lane), (b[0], b_box[1])]


def _draw_edge_polyline(slide, pts: list[tuple], tok: ThemeTokens, dashed: bool) -> None:
    for si in range(len(pts) - 1):
        p, q = pts[si], pts[si + 1]
        conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(p[0]), Inches(p[1]), Inches(q[0]), Inches(q[1]))
        conn.line.color.rgb = _rgb(tok.accent)
        conn.line.width = Pt(1.5)
        ln = conn.line._get_or_add_ln()
        if si == len(pts) - 2:
            tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
            ln.append(tail)
        if dashed:
            dash = ln.makeelement(qn("a:prstDash"), {"val": "dash"})
            ln.append(dash)


def _place_edge_label(lx, ly, lw, lh, a_box, b_box, bboxes):
    # issue #183: the default label slot can land inside a node rect (same-row
    # horizontal edges are the common case); move it to the nearest free band
    # above or below the edge's own nodes instead of drawing text over a box.
    def hit_area(x, y):
        total = 0.0
        for bx, by, bw, bh in bboxes.values():
            ox = min(x + lw, bx + bw) - max(x, bx)
            oy = min(y + lh, by + bh) - max(y, by)
            if ox > 0.02 and oy > 0.02:
                total += ox * oy
        return total

    if hit_area(lx, ly) <= 0:
        return lx, ly
    candidates = [
        (lx, min(a_box[1], b_box[1]) - lh - 0.02),
        (lx, max(a_box[1] + a_box[3], b_box[1] + b_box[3]) + 0.02),
    ]
    scored = sorted((hit_area(x, y), x, y) for x, y in candidates)
    if scored[0][0] > 0:
        log.warning("deck edge label stays overlapped at (%.2f,%.2f): no free band found", lx, ly)
    return scored[0][1], scored[0][2]


def _render_architecture(slide, body, slide_node: SlideNode, tok: ThemeTokens, meta, tracker: SlideBBoxTracker) -> None:
    layers = body.layers
    n = len(layers)
    centers: dict[str, tuple] = {}
    bboxes: dict[str, tuple] = {}
    if body.direction == "LR":
        gap_x = 0.36
        w = (CONTENT_W - (n - 1) * gap_x) / n
        min_node_h = 0.52
        min_node_gap = 0.10
        layer_heights: list[list[float]] = []
        for layer in layers:
            nominal_h = min(1.15, 3.0 / max(len(layer.nodes), 1))
            heights = []
            for node in layer.nodes:
                sublabel_height = estimate_wrapped_height_in(node.sublabel, 10, w - 0.24) if node.sublabel else 0
                label_height = estimate_wrapped_height_in(node.label, 13, w - 0.24)
                heights.append(max(min_node_h, 0.12 + max(0.34, label_height), nominal_h if node.sublabel else label_height + 0.20, 0.58 + sublabel_height if node.sublabel else 0))
            total = sum(heights) + min_node_gap * max(len(layer.nodes) - 1, 0)
            if total > CONTENT_H - 0.48:
                available = max((CONTENT_H - 0.48) - min_node_gap * max(len(layer.nodes) - 1, 0), min_node_h * len(layer.nodes))
                scale = min(available / max(sum(heights), 0.01), 1.0)
                heights = [max(min_node_h, height * scale) for height in heights]
                log.warning("architecture layer %s scaled node heights from %.3f to %.3f inches", layer.layer_id, sum(heights) / len(heights), scale)
            layer_heights.append(heights)
        for li, layer in enumerate(layers):
            x = MARGIN_X + li * (w + gap_x)
            _add_text(slide, x, CONTENT_TOP, w, 0.32, layer.label, 12, tok.text_muted, bold=True)
            nodes = layer.nodes
            heights = layer_heights[li]
            ngap = min(0.18, max(min_node_gap, (CONTENT_H - 0.48 - sum(heights)) / max(len(nodes) - 1, 1)))
            total = sum(heights) + ngap * (len(nodes) - 1)
            ny = CONTENT_TOP + 0.48 + max((CONTENT_H - 0.48 - total) / 2, 0)
            for ni, node in enumerate(nodes):
                filled = node.tone != "neutral"
                fill = {"primary": tok.accent, "warn": tok.warn}.get(node.tone, tok.surface)
                txt = tok.bg if filled else tok.text_primary
                node_h = heights[ni]
                sublabel_height = estimate_wrapped_height_in(node.sublabel, 10, w - 0.24) if node.sublabel else 0
                if node.sublabel and sublabel_height > node_h - 0.58 + 1e-4:
                    log.warning("architecture node %s sublabel requires %.3f inches but only %.3f available", node.id, sublabel_height, node_h - 0.58)
                _add_rect(slide, x, ny, w, node_h, fill, line=None if filled else tok.border, rounded=True, line_pt=1.25)
                _add_text(slide, x + 0.12, ny + 0.12, w - 0.24, 0.34, node.label, 13, txt, bold=True)
                if node.sublabel:
                    _add_text(slide, x + 0.12, ny + 0.5, w - 0.24, max(node_h - 0.58, 0.04), node.sublabel, 10, txt)
                centers[node.id] = (x + w / 2, ny + node_h / 2)
                bboxes[node.id] = (x, ny, w, node_h)
                tracker.register(BBox(x, ny, w, node_h), 13)
                if node.sublabel:
                    tracker.register_text(BBox(x + 0.12, ny + 0.5, w - 0.24, max(node_h - 0.58, 0.04)), 10, node.sublabel)
                ny += node_h + ngap
    else:
        gap_y = 0.26
        h = (CONTENT_H - (n - 1) * gap_y) / n
        for li, layer in enumerate(layers):
            y = CONTENT_TOP + li * (h + gap_y)
            _add_text(slide, MARGIN_X, y + h / 2 - 0.15, 1.65, 0.30, layer.label, 12, tok.text_muted, bold=True)
            nodes = layer.nodes
            nw, ngap = min(1.9, (CONTENT_W - 1.65 - 0.3 - (len(nodes) - 1) * 0.20) / max(len(nodes), 1)), 0.20
            nx = MARGIN_X + 1.65 + 0.30
            for node in nodes:
                filled = node.tone != "neutral"
                fill = {"primary": tok.accent, "warn": tok.warn}.get(node.tone, tok.surface)
                txt = tok.bg if filled else tok.text_primary
                nh = min(h, 0.95)
                _add_rect(slide, nx, y + (h - nh) / 2, nw, nh, fill, line=None if filled else tok.border, rounded=True, line_pt=1.25)
                _add_text(slide, nx + 0.10, y + (h - nh) / 2 + 0.10, nw - 0.20, 0.32, node.label, 13, txt, bold=True)
                if node.sublabel:
                    sublabel_h = fit_font_pt(node.sublabel, nw - 0.20, nh - 0.52, 10, 10, True)[1]
                    _add_text(slide, nx + 0.10, y + (h - nh) / 2 + 0.44, nw - 0.20, sublabel_h, node.sublabel, 10, txt)
                centers[node.id] = (nx + nw / 2, y + h / 2)
                bboxes[node.id] = (nx, y + (h - nh) / 2, nw, nh)
                tracker.register(BBox(nx, y + (h - nh) / 2, nw, nh), 13)
                nx += nw + ngap
    lane_y = CONTENT_TOP + 0.42
    lane_x = MARGIN_X + 1.80
    for edge in body.edges:
        a, b = centers.get(edge.from_node), centers.get(edge.to_node)
        a_box, b_box = bboxes.get(edge.from_node), bboxes.get(edge.to_node)
        if not a or not b or not a_box or not b_box:
            continue
        dashed = edge.style == "dashed"
        start = _box_exit_point(a, b, a_box)
        end = _box_exit_point(b, a, b_box)
        others = [box for nid, box in bboxes.items() if nid not in (edge.from_node, edge.to_node)]
        if any(_segment_hits_box(start, end, box) for box in others):
            # Straight segment would strike a node: reroute through a
            # collision-free corridor between the node bands (issue #181);
            # the outer lane is the last resort.
            lane = lane_y if body.direction == "LR" else lane_x
            pts = _route_elbow(a, b, a_box, b_box, bboxes, body.direction, lane)
            _draw_edge_polyline(slide, pts, tok, dashed)
            if edge.label:
                hi = max(range(len(pts) - 1), key=lambda i: abs(pts[i + 1][0] - pts[i][0]) + abs(pts[i + 1][1] - pts[i][1]))
                p, q = pts[hi], pts[hi + 1]
                if body.direction == "TB" and abs(q[1] - p[1]) < 1e-9:
                    lw = min(0.90, max(0.40, abs(q[0] - p[0])))
                    lx, ly = (p[0] + q[0]) / 2 - lw / 2, p[1] - 0.30
                elif body.direction == "LR" and abs(q[0] - p[0]) < 1e-9:
                    lw = 0.90
                    lx, ly = q[0] + 0.05, (p[1] + q[1]) / 2 - 0.13
                else:
                    lw = min(0.90, max(0.40, abs(q[0] - p[0])))
                    lx, ly = (p[0] + q[0]) / 2 - lw / 2, min(p[1], q[1]) - 0.30
                lx, ly = _place_edge_label(lx, ly, lw, 0.26, a_box, b_box, bboxes)
                _add_text(slide, lx, ly, lw, 0.26, edge.label, 11, tok.text_secondary)
            continue
        _draw_edge_polyline(slide, [start, end], tok, dashed)
        if edge.label:
            if abs(end[0] - start[0]) >= abs(end[1] - start[1]):
                lw = min(0.90, max(0.40, abs(end[0] - start[0])))
                lx = (start[0] + end[0]) / 2 - lw / 2
                ly = min(start[1], end[1]) - 0.30
            else:
                lw = 0.90
                lx = max(start[0], end[0]) + 0.05
                ly = (start[1] + end[1]) / 2 - 0.13
            lx, ly = _place_edge_label(lx, ly, lw, 0.26, a_box, b_box, bboxes)
            _add_text(slide, lx, ly, lw, 0.26, edge.label, 11, tok.text_secondary)


def _render_chart_callout(slide, body, slide_node: SlideNode, tok: ThemeTokens, meta, tracker: SlideBBoxTracker) -> None:
    spec = body.chart
    ctype = {
        "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "line": XL_CHART_TYPE.LINE_MARKERS,
        "scatter": XL_CHART_TYPE.XY_SCATTER,
    }[spec.chart_type]
    chart_w = CONTENT_W * 0.62
    data = CategoryChartData()
    data.categories = spec.categories
    for s in spec.series:
        data.add_series(s.name, s.values)
    gfx = slide.shapes.add_chart(ctype, Inches(MARGIN_X), Inches(CONTENT_TOP), Inches(chart_w), Inches(CONTENT_H), data)
    chart = gfx.chart
    # issue #179: python-pptx leaves autoTitleDeleted=0, so single-series
    # charts get an auto title generated from the series name, painted with
    # the default near-black font — unreadable on dark themes. The slide
    # headline already covers titling, so delete the auto title.
    chart.has_title = False
    chart.has_legend = len(spec.series) > 1
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(11)
    if spec.unit:
        chart.category_axis.axis_title.text_frame.text = spec.unit
        # issue #183: default axis fonts are near-black, unreadable on dark
        # themes (visual QA defect unreadable_contrast).
        for run in chart.category_axis.axis_title.text_frame.paragraphs[0].runs:
            run.font.size = Pt(11)
            run.font.color.rgb = _rgb(tok.text_secondary)
    for axis in (chart.value_axis, chart.category_axis):
        axis.tick_labels.font.size = Pt(11)
        axis.tick_labels.font.color.rgb = _rgb(tok.text_secondary)
    tracker.register(BBox(MARGIN_X, CONTENT_TOP, chart_w, CONTENT_H), 11)
    x = MARGIN_X + chart_w + 0.28
    w = SLIDE_W_IN - MARGIN_X - x
    ih = (CONTENT_H - 0.18 * (len(body.insights[:3]) - 1)) / len(body.insights[:3])
    for i, ins in enumerate(body.insights[:3]):
        y = CONTENT_TOP + i * (ih + 0.18)
        _add_rect(slide, x, y, w, ih, tok.surface, rounded=True)
        _add_text(slide, x + 0.18, y + 0.14, w - 0.36, 0.34, ins.heading, 13.5, tok.accent, bold=True)
        _add_text(slide, x + 0.18, y + 0.52, w - 0.36, ih - 0.66, ins.detail, 12, tok.text_muted)
        tracker.register(BBox(x, y, w, ih), 12)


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


def _title_font_pt(slide_node: SlideNode, tok: ThemeTokens, auto_shrink: bool, min_font_pt: float) -> float:
    pt, _ = fit_font_pt(slide_node.title, CONTENT_W, 0.62, start_pt=24.0, min_pt=min_font_pt, auto_shrink=auto_shrink)
    return pt


_CHART_NS = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"


def _fix_unsigned_axids(prs: Presentation) -> int:
    # python-pptx's chart XML templates hardcode negative axis ids in both
    # c:axId and c:crossAx (upstream scanny/python-pptx), but ECMA-376 types
    # both as xs:unsignedInt (issue #145). Map every negative id to its
    # two's-complement unsigned value; plot-area references use the same
    # values, so axis pairing survives the rewrite.
    unsigned_tags = {f"{_CHART_NS}axId", f"{_CHART_NS}crossAx"}
    fixed = 0
    for slide in prs.slides:
        for shape in slide.shapes:
            if not shape.has_chart:
                continue
            for node in shape.chart._chartSpace.iter():
                if node.tag not in unsigned_tags:
                    continue
                raw = node.get("val")
                if raw and int(raw) < 0:
                    node.set("val", str(int(raw) & 0xFFFFFFFF))
                    fixed += 1
    return fixed


class PythonPptxBackend:
    # Spec PptxBackend protocol implementation: 100% native editable output
    # (textboxes, tables, connectors, chart XML). last_slide_stats exposes
    # per-slide min font and overlap pair counts for visual telemetry.
    def __init__(self) -> None:
        self.last_slide_stats: list[SlideRenderStats] = []

    def build_pptx(self, ast: DeckAST, auto_shrink: bool = True, min_font_pt: float = 11.0) -> tuple[bytes, list[dict]]:
        # Issue #135: tokens_override (from /v1/templates/{name}/tokens)
        # takes precedence over the named theme so brain-compiled decks
        # carry the Fusion master's brand colors.
        if ast.theme.tokens_override:
            tok = ThemeTokens(**ast.theme.tokens_override)
        else:
            tok = THEME_REGISTRY[ast.theme.theme_id]
        if ast.theme.accent_hex:
            tok = tok.with_accent(ast.theme.accent_hex)
        prs = Presentation()
        prs.slide_width = SLIDE_W_EMU
        prs.slide_height = SLIDE_H_EMU
        blank = prs.slide_layouts[6]
        diagnostics: list[dict] = []
        stats: list[SlideRenderStats] = []
        for page, slide_node in enumerate(ast.slides, start=1):
            slide = prs.slides.add_slide(blank)
            _set_bg(slide, tok.bg)
            tracker = SlideBBoxTracker(slide_node.slide_id, page)
            title_pt = _title_font_pt(slide_node, tok, auto_shrink, min_font_pt)
            if title_pt <= min_font_pt + 1e-9 and len(slide_node.title) > 28 and auto_shrink:
                diagnostics.append({
                    "code": "E_FONT_BELOW_FLOOR", "severity": "error",
                    "slide_id": slide_node.slide_id, "page_index": page,
                    "json_path": "$.title", "actual": title_pt, "limit": min_font_pt,
                    "message": f"title needs {title_pt}pt at floor {min_font_pt}pt",
                    "fix_hint": "Compress the title copy to 28 zh units or fewer",
                })
            _chrome(slide, slide_node, tok, tracker, title_pt)
            body = slide_node.body
            _RENDERERS[body.kind](slide, body, slide_node, tok, ast.meta, tracker)
            if body.kind not in FULL_BLEED_LAYOUTS:
                for shape in slide.shapes:
                    bottom = (shape.top + shape.height) / 914400
                    if shape.top / 914400 >= TAKEAWAY_TOP:
                        continue
                    if bottom > CONTENT_BOTTOM + 0.001:
                        log.error("slide %s content exceeds bottom boundary: %.3f", slide_node.slide_id, bottom)
                        diagnostics.append({
                            "code": "E_FONT_BELOW_FLOOR", "severity": "error",
                            "slide_id": slide_node.slide_id, "page_index": page,
                            "json_path": "$.body", "actual": round(bottom, 4), "limit": CONTENT_BOTTOM,
                            "message": f"Content extends to {bottom:.3f} inches below safe boundary {CONTENT_BOTTOM:.3f}",
                            "fix_hint": "Shorten the copy or split the content across slides",
                        })
            diags = tracker.detect_overlaps() + tracker.detect_overflow()
            diagnostics += diags
            stats.append(SlideRenderStats(
                min_rendered_font_pt=tracker.min_font_pt if tracker.min_font_pt < 90 else 12.0,
                overlap_pairs=len(diags),
            ))
            if slide_node.speaker_notes:
                slide.notes_slide.notes_text_frame.text = slide_node.speaker_notes
        buf = io.BytesIO()
        fixed_ids = _fix_unsigned_axids(prs)
        prs.save(buf)
        data = buf.getvalue()
        self.last_slide_stats = stats
        log.info("rendered deck %s: %d slides, %d bytes, %d render diagnostics, %d unsigned axIds", ast.meta.title, len(ast.slides), len(data), len(diagnostics), fixed_ids)
        return data, diagnostics


def render_deck(ast: DeckAST, auto_shrink: bool = True, min_font_pt: float = 11.0) -> tuple[bytes, list[dict]]:
    # Backwards-compatible facade over the backend class.
    return PythonPptxBackend().build_pptx(ast, auto_shrink=auto_shrink, min_font_pt=min_font_pt)
