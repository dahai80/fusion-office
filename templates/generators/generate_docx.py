#!/usr/bin/env python3
"""Fusion Office 母板 — DOCX 生成器
产出: dist/Fusion-Master-DOCX.docx
- 重建全套样式表 (Title/H1-H3/Body/Quote/Caption/Table)
- 封面页 + 目录占位 + 正文样张 + 页眉页脚与页码域
"""
import json
from pathlib import Path

from docx import Document
from docx.shared import Pt, Mm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

ROOT = Path(__file__).resolve().parent.parent
T = json.loads((ROOT / "fusion-tokens.json").read_text())
def rgb(key): return RGBColor.from_string(T["color"][key].lstrip("#"))
LATIN, CJK = T["font"]["latinBody"], T["font"]["cjkHeading"]


def set_font(style, size, color, bold=False, name_latin=LATIN, name_cjk=CJK):
    f = style.font
    f.name = name_latin
    f.size = Pt(size); f.bold = bold; f.color.rgb = color
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.append(rf)
    rf.set(qn("w:eastAsia"), name_cjk)


def add_field(par, instr):
    r = par.add_run()
    fld1, fld2, fld3 = OxmlElement("w:fldChar"), OxmlElement("w:instrText"), OxmlElement("w:fldChar")
    fld1.set(qn("w:fldCharType"), "begin")
    fld2.set(qn("xml:space"), "preserve"); fld2.text = instr
    fld3.set(qn("w:fldCharType"), "end")
    r._r.append(fld1)
    r2 = par.add_run(); r2._r.append(fld2)
    r3 = par.add_run(); r3._r.append(fld3)
    return r3


def shade(cell, hexval):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:fill"), hexval)
    tcPr.append(sh)


def bottom_border(par, color="0071E3", size=12):
    pPr = par._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    b = OxmlElement("w:bottom")
    b.set(qn("w:val"), "single"); b.set(qn("w:sz"), str(size))
    b.set(qn("w:space"), "4"); b.set(qn("w:color"), color)
    pbdr.append(b); pPr.append(pbdr)


def build():
    doc = Document()

    # ---------- 页面与页边距 ----------
    for sec in doc.sections:
        sec.page_width, sec.page_height = Mm(210), Mm(297)
        sec.top_margin = sec.bottom_margin = Mm(T["spacing"]["pageMarginMm"])
        sec.left_margin = sec.right_margin = Mm(22)

    # ---------- 样式表 ----------
    st = doc.styles
    set_font(st["Normal"], T["typeScale"]["body"], rgb("ink"))
    st["Normal"].paragraph_format.line_spacing = 1.5
    st["Normal"].paragraph_format.space_after = Pt(6)

    set_font(st["Title"], T["typeScale"]["display"], rgb("ink"), bold=True)
    set_font(st["Heading 1"], T["typeScale"]["h1"], rgb("primary"), bold=True)
    st["Heading 1"].paragraph_format.space_before = Pt(18)
    set_font(st["Heading 2"], T["typeScale"]["h2"], rgb("ink"), bold=True)
    set_font(st["Heading 3"], T["typeScale"]["h3"], rgb("slate"), bold=True)

    q = st.add_style("Fusion Quote", 1)          # 1 = paragraph
    set_font(q, 13, rgb("slate"))
    q.paragraph_format.left_indent = Mm(8)
    q.paragraph_format.space_before = Pt(10)
    for r in q.element.xpath(".//w:rPr"): pass
    bottom_border_par = None
    # 引用样式加左侧蓝边
    pPr = q.element.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr"); left = OxmlElement("w:left")
    left.set(qn("w:val"), "single"); left.set(qn("w:sz"), "18")
    left.set(qn("w:space"), "8"); left.set(qn("w:color"), "0071E3")
    pbdr.append(left); pPr.append(pbdr)

    cap = st.add_style("Fusion Caption", 1)
    set_font(cap, T["typeScale"]["caption"], rgb("slateLight"))

    # ---------- 页眉 / 页脚 ----------
    sec = doc.sections[0]
    hp = sec.header.paragraphs[0]
    hp.text = "Fusion Office 母板 · Local-first · Apple Silicon"
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for r in hp.runs: r.font.size = Pt(8); r.font.color.rgb = rgb("slateLight"); r.font.name = LATIN
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run("第 "); r.font.size = Pt(9); r.font.color.rgb = rgb("slateLight")
    pr = add_field(fp, " PAGE ")
    pr.font.size = Pt(9); pr.font.color.rgb = rgb("slate")
    r = fp.add_run(" 页 · 共 "); r.font.size = Pt(9); r.font.color.rgb = rgb("slateLight")
    pr = add_field(fp, " NUMPAGES ")
    pr.font.size = Pt(9); pr.font.color.rgb = rgb("slate")
    r = fp.add_run(" 页"); r.font.size = Pt(9); r.font.color.rgb = rgb("slateLight")

    # ---------- 封面 ----------
    p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(150)
    t = doc.add_paragraph(style="Title"); t.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = t.add_run("Fusion Office 全系列母板"); r.font.color.rgb = rgb("ink")
    sub = doc.add_paragraph()
    r = sub.add_run("DOCX 模板 · 统一设计令牌 · 2026-12")
    r.font.size = Pt(16); r.font.color.rgb = rgb("primary")
    bar = doc.add_paragraph()
    bottom_border(bar, "0071E3", 18)
    meta = doc.add_paragraph(); meta.paragraph_format.space_before = Pt(220)
    r = meta.add_run("Fusion · Local-first · Apple Silicon · Zero cloud\ngithub.com/dahai80")
    r.font.size = Pt(11); r.font.color.rgb = rgb("slateLight")
    doc.add_page_break()

    # ---------- 目录 ----------
    doc.add_paragraph("目录", style="Heading 1")
    toc_par = doc.add_paragraph()
    add_field(toc_par, ' TOC \\o "1-3" \\h \\z \\u ')
    tip = doc.add_paragraph("（在 Word / WPS 中右键更新域即可生成目录）", style="Fusion Caption")
    doc.add_page_break()

    # ---------- 正文样张 ----------
    doc.add_paragraph("1 正文样式", style="Heading 1")
    doc.add_paragraph("这是 Normal 正文样式：12 pt，1.5 倍行距，中文 PingFang SC，西文 Helvetica Neue。"
                      "文档默认页边距 20 mm，页眉页脚自动携带品牌信息与页码域。")
    doc.add_paragraph("2 二级标题", style="Heading 2")
    doc.add_paragraph("3 三级标题", style="Heading 3")
    doc.add_paragraph("关键句使用引用样式：让算力长在统一的内存里，让数据留在你自己的设备上。",
                      style="Fusion Quote")
    doc.add_paragraph("表注 / 图片说明使用 Fusion Caption 样式。", style="Fusion Caption")

    doc.add_paragraph("1.1 表格规范", style="Heading 2")
    heads = ["模块", "颜色", "字号", "用途"]
    rows = [
        ["强调", "#0071E3", "同正文", "链接、关键数字、H1"],
        ["正文", "#0F172A", "12 pt", "Normal 段落"],
        ["辅助", "#475569", "12 pt", "说明、引用"],
        ["弱化", "#94A3B8", "9 pt", "页眉页脚、Caption"],
    ]
    tbl = doc.add_table(rows=1 + len(rows), cols=4)
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(heads):
        c = tbl.rows[0].cells[j]; c.text = h
        shade(c, "0071E3")
        for par in c.paragraphs:
            for run in par.runs:
                run.font.bold = True; run.font.color.rgb = rgb("white"); run.font.size = Pt(10.5)
    for i, row in enumerate(rows, start=1):
        for j, v in enumerate(row):
            c = tbl.rows[i].cells[j]; c.text = v
            if i % 2 == 0: shade(c, "F5F5F7")

    out = ROOT / "Fusion-Master-DOCX.docx"
    doc.save(out)
    print(f"OK  {out}")


if __name__ == "__main__":
    build()
