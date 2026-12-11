#!/usr/bin/env python3
"""Fusion Office 母板 — PDF 生成器
产出: dist/Fusion-Master-PDF.pdf
- 封面页 + 正文页模板 (页眉横线 / 页脚页码) + 标题/引用/表格/KPI 样张
- 中文回退: 优先 PingFang, 缺失时降级到内置 CJK 字体
"""
import json
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph,
                                Spacer, Table, TableStyle, PageBreak, NextPageTemplate)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT = Path(__file__).resolve().parent.parent
T = json.loads((ROOT / "fusion-tokens.json").read_text())
def c(k): return HexColor(T["color"][k])
MARGIN = T["spacing"]["pageMarginMm"] * mm

FONT_CJK = "FusionCJK"
FONT_CJK_BOLD = "FusionCJK-Bold"
_CJK_CANDS = [  # (regular, bold, subfont_index)
    (ROOT / "generators" / "fonts" / "NotoSansCJKsc-Regular.ttf", ROOT / "generators" / "fonts" / "NotoSansCJKsc-Bold.ttf", 0),
    ("/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/PingFang.ttc", 0),
    ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", None, 0),
]
_reg = False
for reg, bold, idx in _CJK_CANDS:
    if Path(reg).exists():
        try:
            pdfmetrics.registerFont(TTFont(FONT_CJK, reg, subfontIndex=idx))
            if bold and Path(bold).exists():
                pdfmetrics.registerFont(TTFont(FONT_CJK_BOLD, bold, subfontIndex=idx))
            else:
                FONT_CJK_BOLD = FONT_CJK
            _reg = True
            break
        except Exception as e:
            print(f"font fallback: {reg}: {e}")
if not _reg:
    FONT_CJK = FONT_CJK_BOLD = "Helvetica"


def s(name, **kw):
    base = dict(fontName=FONT_CJK, fontSize=T["typeScale"]["body"],
                leading=T["typeScale"]["body"] * 1.6, textColor=c("ink"))
    base.update(kw)
    return ParagraphStyle(name, **base)


ST = {
    "display": s("display", fontSize=T["typeScale"]["display"], leading=48,
                 textColor=c("ink"), fontName=FONT_CJK_BOLD),
    "sub": s("sub", fontSize=16, leading=24, textColor=c("primary")),
    "h1": s("h1", fontSize=T["typeScale"]["h1"], leading=34, textColor=c("primary"),
            fontName=FONT_CJK_BOLD, spaceBefore=18, spaceAfter=8),
    "h2": s("h2", fontSize=T["typeScale"]["h2"], leading=26, textColor=c("ink"),
            fontName=FONT_CJK_BOLD, spaceBefore=14, spaceAfter=6),
    "body": s("body"),
    "quote": s("quote", fontSize=13, leading=22, textColor=c("slate"), leftIndent=10,
               borderPadding=6, spaceBefore=10, spaceAfter=10,
               borderColor=c("primary"), borderWidth=0, backColor=c("surface")),
    "caption": s("caption", fontSize=T["typeScale"]["caption"], leading=14,
                 textColor=c("slateLight")),
    "white": s("white", fontSize=44, leading=56, textColor=c("white")),
}


def cover(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(c("ink")); canvas.rect(0, 0, A4[0], A4[1], stroke=0, fill=1)
    canvas.setFillColor(c("primary")); canvas.rect(0, 0, 6 * mm, A4[1], stroke=0, fill=1)
    canvas.setFillColor(c("white")); canvas.setFont(FONT_CJK_BOLD, 40)
    canvas.drawString(24 * mm, 170 * mm, "Fusion Office 全系列母板")
    canvas.setFillColor(c("sky")); canvas.setFont(FONT_CJK, 15)
    canvas.drawString(24 * mm, 156 * mm, "PDF 模板 · 统一设计令牌 · 2026-12")
    canvas.setStrokeColor(c("primary")); canvas.setLineWidth(2.5)
    canvas.line(24 * mm, 146 * mm, 24 * mm + 40 * mm, 146 * mm)
    canvas.setFillColor(c("slateLight")); canvas.setFont(FONT_CJK, 10)
    canvas.drawString(24 * mm, 26 * mm, "Fusion · Local-first · Apple Silicon · Zero cloud   |   github.com/dahai80")
    canvas.restoreState()


def body_page(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(c("border")); canvas.setLineWidth(0.7)
    canvas.line(MARGIN, A4[1] - 14 * mm, A4[0] - MARGIN, A4[1] - 14 * mm)
    canvas.setFillColor(c("slateLight")); canvas.setFont(FONT_CJK, 8)
    canvas.drawString(MARGIN, A4[1] - 12 * mm, "Fusion Office 母板 · PDF")
    canvas.drawRightString(A4[0] - MARGIN, A4[1] - 12 * mm, T["brand"]["tagline"])
    canvas.setFillColor(c("slate"))
    canvas.drawCentredString(A4[0] / 2, 12 * mm, f"— {doc.page} —")
    canvas.restoreState()


def kpi_table():
    def cell(v, ck):
        return [Paragraph(v, s("k", fontSize=24, leading=28, textColor=c(ck))),
                Paragraph({"primary": "无损推测解码", "green": "tok/s · 2-bit",
                           "purple": "Harness 用例", "orange": "云依赖"}[ck],
                          s("kl", fontSize=9, textColor=c("slate")))]
    data = [[cell("2.47×", "primary"), cell("12.9", "green"),
             cell("79/79", "purple"), cell("0", "orange")]]
    t = Table(data, colWidths=(A4[0] - 2 * MARGIN) / 4)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c("surface")),
        ("BOX", (0, 0), (-1, -1), 0.7, c("border")),
        ("INNERGRID", (0, 0), (-1, -1), 0.7, c("border")),
        ("TOPPADDING", (0, 0), (-1, -1), 12), ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))
    return t


def build():
    doc = BaseDocTemplate(str(ROOT / "Fusion-Master-PDF.pdf"),
                          pagesize=A4, title="Fusion Office Master PDF", author="Fusion")
    frame_c = Frame(MARGIN, MARGIN, A4[0] - 2 * MARGIN, A4[1] - 2 * MARGIN)
    frame_b = Frame(MARGIN, 20 * mm, A4[0] - 2 * MARGIN, A4[1] - MARGIN - 20 * mm)
    doc.addPageTemplates([
        PageTemplate(id="cover", frames=[frame_c], onPage=cover),
        PageTemplate(id="body", frames=[frame_b], onPage=body_page),
    ])

    story = [NextPageTemplate("body"), Spacer(1, 1), PageBreak()]

    story += [
        Paragraph("1 正文版式", ST["h1"]),
        Paragraph("正文 12 pt、1.6 倍行距，页边距 20 mm；每页页眉带品牌横线，页脚居中页码。"
                  "中文回退顺序：PingFang SC → Noto Sans CJK → 内置字体，生成脚本自动探测。", ST["body"]),
        Paragraph("1.1 标题层级", ST["h2"]),
        Paragraph("H1 使用主题蓝 #0071E3，H2/H3 使用墨色与石板灰，形成清晰的信息层级。", ST["body"]),
        Paragraph("让算力长在统一的内存里，让数据留在你自己的设备上。", ST["quote"]),
        Paragraph("1.2 数据卡片", ST["h2"]),
        kpi_table(),
        Spacer(1, 6),
        Paragraph("KPI 卡片：浅灰底 + 0.7 pt 边框，数值按语义取色（蓝=主指标，绿=正向，红=负向）。", ST["caption"]),
        Paragraph("1.3 表格", ST["h2"]),
        Table(
            [[Paragraph(h, s("th", textColor=c("white"), fontSize=10.5)) for h in
              ["令牌", "色值", "用途"]]] +
            [[Paragraph(a, ST["body"]), Paragraph(b, ST["body"]), Paragraph(d, ST["body"])]
             for a, b, d in [
                 ("primary", "#0071E3", "H1 / 链接 / 图表主色"),
                 ("ink", "#0F172A", "正文与标题"),
                 ("slate", "#475569", "辅助说明"),
                 ("surface", "#F5F5F7", "引用底色、隔行"),
             ]],
            colWidths=[90, 110, None],
        ),
    ]
    # 表格样式
    tbl = story[-1]
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c("primary")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [c("white"), c("surface")]),
        ("GRID", (0, 0), (-1, -1), 0.5, c("border")),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    doc.build(story)
    print(f"OK  {ROOT / 'dist' / 'Fusion-Master-PDF.pdf'}")


if __name__ == "__main__":
    build()
