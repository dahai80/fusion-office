# PDF write-back (issue #103): markdown -> PDF, mirroring the docx/xlsx
# write semantics (headings, paragraphs, pipe tables) so one markdown
# contract covers all three formats. reportlab renders; CJK rides on the
# built-in STSong-Light Adobe CID font — no TTF assets shipped, no system
# font installation required (the repo's Noto faces carry no CJK glyphs).

from __future__ import annotations

import html
import io
import logging

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from .markdown import parse_blocks

logger = logging.getLogger("office_api.pdf_write")

FONT = "STSong-Light"

_HEAD_SIZES = {1: 20, 2: 16, 3: 13, 4: 12, 5: 11, 6: 11}


def _styles() -> dict[str, ParagraphStyle]:
    body = ParagraphStyle("body", fontName=FONT, fontSize=10.5, leading=16, spaceAfter=6)
    styles = {"body": body}
    for level, size in _HEAD_SIZES.items():
        styles[f"h{level}"] = ParagraphStyle(
            f"h{level}",
            fontName=FONT,
            fontSize=size,
            leading=size + 6,
            spaceBefore=12 if level <= 2 else 8,
            spaceAfter=6,
        )
    return styles


def _table(rows: list[list[str]], styles: dict[str, ParagraphStyle]) -> Table:
    body = styles["body"]
    data = [[Paragraph(html.escape(cell), body) for cell in row] for row in rows]
    table = Table(data, colWidths=[(180 * mm) / max(len(rows[0]), 1)] * len(rows[0]))
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c8ccd4")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef0f4")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def write_pdf_from_markdown(markdown: str) -> bytes:
    pdfmetrics.registerFont(UnicodeCIDFont(FONT))
    styles = _styles()
    story: list = []
    for block in parse_blocks(markdown):
        if block["kind"] == "heading":
            level = min(int(block.get("level") or 1), 6)
            story.append(Paragraph(html.escape(block["text"]), styles[f"h{level}"]))
        elif block["kind"] == "para":
            story.append(Paragraph(html.escape(block["text"]), styles["body"]))
        elif block["kind"] == "table" and block.get("rows"):
            story.append(_table(block["rows"], styles))
            story.append(Paragraph("", styles["body"]))
    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, title="fusion-office document").build(story)
    written = buffer.getvalue()
    logger.info("wrote pdf from markdown: %d bytes", len(written))
    return written
