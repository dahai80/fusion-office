#!/usr/bin/env python3
"""Fusion Office 母板 — PPTX 生成器
产出: dist/Fusion-Master-PPTX.pptx
- 改写 ppt/theme/theme1.xml, 让幻灯片母版/版式在 PowerPoint "设计→变体" 里就是 Fusion 配色
- 9 种版式样张: 封面 / 目录 / 章节页 / 单栏正文 / 双栏 / 图表 / KPI / 引用 / 结尾
"""
import json, shutil, sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

ROOT = Path(__file__).resolve().parent.parent
TOKENS = json.loads((ROOT / "fusion-tokens.json").read_text())
C = {k: RGBColor.from_string(v.lstrip("#")) for k, v in TOKENS["color"].items()}
FONT = TOKENS["font"]["latinBody"]
FONT_CJK = TOKENS["font"]["cjkHeading"]

THEME_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Fusion Office">
<a:themeElements>
<a:clrScheme name="Fusion">
<a:dk1><a:srgbClr val="0F172A"/></a:dk1>
<a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
<a:dk2><a:srgbClr val="475569"/></a:dk2>
<a:lt2><a:srgbClr val="F5F5F7"/></a:lt2>
<a:accent1><a:srgbClr val="0071E3"/></a:accent1>
<a:accent2><a:srgbClr val="38BDF8"/></a:accent2>
<a:accent3><a:srgbClr val="2EA44F"/></a:accent3>
<a:accent4><a:srgbClr val="F97316"/></a:accent4>
<a:accent5><a:srgbClr val="8957E5"/></a:accent5>
<a:accent6><a:srgbClr val="E5484D"/></a:accent6>
<a:hlink><a:srgbClr val="0071E3"/></a:hlink>
<a:folHlink><a:srgbClr val="8957E5"/></a:folHlink>
</a:clrScheme>
<a:fontScheme name="Fusion">
<a:majorFont>
<a:latin typeface="Helvetica Neue"/><a:ea typeface="PingFang SC"/><a:cs typeface=""/>
</a:majorFont>
<a:minorFont>
<a:latin typeface="Helvetica Neue"/><a:ea typeface="PingFang SC"/><a:cs typeface=""/>
</a:minorFont>
</a:fontScheme>
<a:fmtScheme name="Fusion">
<a:fillStyleLst>
<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:tint val="60000"/></a:schemeClr></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:tint val="30000"/></a:schemeClr></a:solidFill>
</a:fillStyleLst>
<a:lnStyleLst>
<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>
<a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>
<a:ln w="28575"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>
</a:lnStyleLst>
<a:effectStyleLst>
<a:effectStyle><a:effectLst/></a:effectStyle>
<a:effectStyle><a:effectLst/></a:effectStyle>
<a:effectStyle><a:effectLst/></a:effectStyle>
</a:effectStyleLst>
<a:bgFillStyleLst>
<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:tint val="95000"/></a:schemeClr></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:tint val="90000"/></a:schemeClr></a:solidFill>
</a:bgFillStyleLst>
</a:fmtScheme>
</a:themeElements>
</a:theme>
"""

W, H = Inches(13.333), Inches(7.5)


def blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def bg(slide, color):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color


def box(slide, x, y, w, h, fill=None, line=None, line_w=None):
    from pptx.enum.shapes import MSO_SHAPE
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    sh.shadow.inherit = False
    if fill is None:
        sh.fill.background()
    else:
        sh.fill.solid(); sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = line_w or Pt(1)
    return sh


def text(slide, x, y, w, h, runs, size=18, color=None, bold=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.15, font=FONT):
    """runs: str 或 [(text, {size,color,bold,font}), ...] 列表; 每项一段"""
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    items = runs if isinstance(runs, list) else [runs]
    for i, item in enumerate(items):
        t, opt = (item, {}) if isinstance(item, str) else item
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = opt.get("align", align)
        p.line_spacing = opt.get("line_spacing", line_spacing)
        r = p.add_run(); r.text = t
        r.font.name = opt.get("font", font)
        r.font.size = Pt(opt.get("size", size))
        r.font.bold = opt.get("bold", bold)
        r.font.color.rgb = opt.get("color", color or C["ink"])
    return tb


def footer(slide, idx):
    text(slide, Inches(0.6), Inches(7.05), Inches(6), Inches(0.3),
         [("Fusion · " + TOKENS["brand"]["tagline"], {"size": 9, "color": C["slateLight"]})])
    text(slide, Inches(12.2), Inches(7.05), Inches(0.6), Inches(0.3),
         [(f"{idx:02d}", {"size": 9, "color": C["slateLight"], "bold": True})], align=PP_ALIGN.RIGHT)


def accent_bar(slide, x, y, w=Inches(0.9), h=Inches(0.07), color=None):
    box(slide, x, y, w, h, fill=color or C["primary"])


def build():
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    n = 0

    # ---- 1 封面 ----
    n += 1; s = blank(prs); bg(s, C["ink"])
    box(s, 0, 0, Inches(0.18), H, fill=C["primary"])
    box(s, Inches(0.18), 0, Inches(13.153), Inches(7.5) - Inches(0), fill=C["ink"])
    text(s, Inches(1.1), Inches(2.15), Inches(11), Inches(1.6),
         [("Fusion Office 全系列母板", {"size": 44, "bold": True, "color": C["white"]})])
    text(s, Inches(1.1), Inches(3.55), Inches(11), Inches(0.7),
         [("PPTX · DOCX · XLSX · PDF — 一套设计令牌，四种载体",
           {"size": 18, "color": C["sky"]})])
    accent_bar(s, Inches(1.1), Inches(4.5), Inches(1.6), Inches(0.08))
    text(s, Inches(1.1), Inches(6.3), Inches(11), Inches(0.5),
         [("Fusion · Local-first · Apple Silicon · Zero cloud   |   2026.12",
           {"size": 12, "color": C["slateLight"]})])

    # ---- 2 目录 ----
    n += 1; s = blank(prs); bg(s, C["white"])
    text(s, Inches(0.9), Inches(0.7), Inches(4), Inches(0.8),
         [("目录", {"size": 32, "bold": True, "color": C["ink"]})])
    accent_bar(s, Inches(0.9), Inches(1.5))
    items = [("01", "章节页与正文版式"), ("02", "数据与图表规范"), ("03", "引用与团队页"), ("04", "设计令牌速查")]
    for i, (num, t) in enumerate(items):
        y = Inches(2.3 + i * 1.1)
        text(s, Inches(0.9), y, Inches(1.2), Inches(0.7),
             [(num, {"size": 26, "bold": True, "color": C["primary"]})])
        text(s, Inches(2.2), y + Inches(0.06), Inches(9), Inches(0.7),
             [(t, {"size": 20, "color": C["ink"]})])
        box(s, Inches(0.9), y + Inches(0.75), Inches(11.5), Pt(1), fill=C["border"])
    footer(s, n)

    # ---- 3 章节页 ----
    n += 1; s = blank(prs); bg(s, C["surface"])
    box(s, Inches(6.4), 0, Inches(6.933), H, fill=C["primary"])
    text(s, Inches(1.0), Inches(2.6), Inches(5), Inches(1),
         [("SECTION 01", {"size": 16, "bold": True, "color": C["primary"]})])
    text(s, Inches(1.0), Inches(3.1), Inches(5), Inches(1.4),
         [("版式体系", {"size": 38, "bold": True, "color": C["ink"]})])
    text(s, Inches(7.4), Inches(3.0), Inches(5.2), Inches(2.5),
         [("统一网格、字号与间距：\n13.33 × 7.5 in 画布，1.6 cm 边距，\n8 pt 间距基准。", {"size": 16, "color": C["white"]})])

    # ---- 4 单栏正文 ----
    n += 1; s = blank(prs); bg(s, C["white"])
    text(s, Inches(0.9), Inches(0.55), Inches(10), Inches(0.7),
         [("正文页：标题 + 一级要点", {"size": 26, "bold": True, "color": C["ink"]})])
    accent_bar(s, Inches(0.9), Inches(1.3))
    bullets = [
        ("标题 26 pt / 正文 16 pt", "正文行距 1.15，中文使用 PingFang SC，西文 Helvetica Neue。"),
        ("强调只用主题蓝", "关键数字与关键词使用 #0071E3，其余保持墨色 #0F172A。"),
        ("一页一个论点", "每页承载一个信息层级；更多内容拆到下一页而不是缩小字号。"),
    ]
    for i, (h, b) in enumerate(bullets):
        y = Inches(1.9 + i * 1.55)
        box(s, Inches(0.9), y + Inches(0.08), Inches(0.12), Inches(1.0), fill=C["sky"])
        text(s, Inches(1.3), y, Inches(11), Inches(0.5), [(h, {"size": 17, "bold": True})])
        text(s, Inches(1.3), y + Inches(0.5), Inches(11), Inches(0.6), [(b, {"size": 13, "color": C["slate"]})])
    footer(s, n)

    # ---- 5 双栏 ----
    n += 1; s = blank(prs); bg(s, C["white"])
    text(s, Inches(0.9), Inches(0.55), Inches(10), Inches(0.7),
         [("双栏对比页", {"size": 26, "bold": True, "color": C["ink"]})])
    accent_bar(s, Inches(0.9), Inches(1.3))
    for i, (title, col, pts) in enumerate([
        ("本地优先", C["primary"], ["100% 离线推理", "数据不出设备", "OPFS / 本地存储"]),
        ("云端协同", C["slateLight"], ["可选网关路由", "混合集群调度", "按需弹性扩展"]),
    ]):
        x = Inches(0.9 + i * 5.95)
        box(s, x, Inches(1.9), Inches(5.55), Inches(4.6), fill=C["surface"])
        box(s, x, Inches(1.9), Inches(5.55), Inches(0.12), fill=col)
        text(s, x + Inches(0.4), Inches(2.25), Inches(4.8), Inches(0.6),
             [(title, {"size": 20, "bold": True, "color": C["ink"]})])
        text(s, x + Inches(0.4), Inches(3.0), Inches(4.8), Inches(3.2),
             [("•  " + p, {"size": 15, "color": C["slate"], "line_spacing": 1.6}) for p in pts])
    footer(s, n)

    # ---- 6 图表页 ----
    n += 1; s = blank(prs); bg(s, C["white"])
    text(s, Inches(0.9), Inches(0.55), Inches(10), Inches(0.7),
         [("图表页：tok/s 对比", {"size": 26, "bold": True, "color": C["ink"]})])
    accent_bar(s, Inches(0.9), Inches(1.3))
    cd = [[B, val, None] for B, val in [
        ("base", 5.0), ("GEMM", 3.2), ("attn+ffn", 5.5),
        ("attn+ffn+mlp", 7.1), ("+kv", 9.1), ("+quant", 12.9),
    ]]
    cd = [[c[0], c[1], None] for c in cd]
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    data = CategoryChartData()
    data.categories = ["base", "GEMM", "attn+ffn", "attn+ffn+mlp", "+kv", "+quant"]
    data.add_series("tok/s", (5.0, 3.2, 5.5, 7.1, 9.1, 12.9))
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,
                            Inches(0.9), Inches(1.8), Inches(8.6), Inches(4.9), data)
    ch = gf.chart
    ch.has_legend = False
    ser = ch.plots[0].series[0]
    ser.format.fill.solid(); ser.format.fill.fore_color.rgb = C["primary"]
    ch.plots[0].gap_width = 60
    text(s, Inches(9.9), Inches(2.0), Inches(2.9), Inches(4.0),
         [("读法", {"size": 15, "bold": True}),
          ("优化逐级叠加，\n2-bit 量化带来\n12.9 tok/s。", {"size": 13, "color": C["slate"], "line_spacing": 1.5}),
          ("图表主色 #0071E3，\n对比色按令牌顺序取。", {"size": 13, "color": C["slateLight"], "line_spacing": 1.5})])
    footer(s, n)

    # ---- 7 KPI ----
    n += 1; s = blank(prs); bg(s, C["surface"])
    text(s, Inches(0.9), Inches(0.7), Inches(10), Inches(0.7),
         [("数据卡片页", {"size": 26, "bold": True, "color": C["ink"]})])
    kpis = [("2.47×", "无损推测解码", "primary"), ("12.9", "tok/s · 2-bit", "green"),
            ("79/79", "Harness 用例", "purple"), ("0", "云依赖", "orange")]
    for i, (v, label, ck) in enumerate(kpis):
        x = Inches(0.9 + i * 3.0)
        box(s, x, Inches(2.2), Inches(2.7), Inches(2.6), fill=C["white"])
        box(s, x, Inches(2.2), Inches(2.7), Inches(0.1), fill=C[ck])
        text(s, x + Inches(0.25), Inches(2.65), Inches(2.2), Inches(1.0),
             [(v, {"size": 34, "bold": True, "color": C[ck]})])
        text(s, x + Inches(0.25), Inches(3.8), Inches(2.2), Inches(0.6),
             [(label, {"size": 13, "color": C["slate"]})])
    footer(s, n)

    # ---- 8 引用 ----
    n += 1; s = blank(prs); bg(s, C["ink"])
    text(s, Inches(1.6), Inches(2.0), Inches(10), Inches(1.2),
         [("“", {"size": 72, "bold": True, "color": C["primary"]})])
    text(s, Inches(1.7), Inches(3.1), Inches(9.9), Inches(1.8),
         [("让算力长在统一的内存里，让数据留在你自己的设备上。",
           {"size": 26, "bold": True, "color": C["white"], "line_spacing": 1.4})])
    accent_bar(s, Inches(1.7), Inches(5.2), Inches(1.2))
    text(s, Inches(1.7), Inches(5.5), Inches(9), Inches(0.5),
         [("— Fusion 设计原则", {"size": 14, "color": C["slateLight"]})])
    footer(s, n)

    # ---- 9 结尾 ----
    n += 1; s = blank(prs); bg(s, C["primary"])
    text(s, Inches(1.1), Inches(2.9), Inches(11), Inches(1.2),
         [("谢谢", {"size": 48, "bold": True, "color": C["white"]})])
    text(s, Inches(1.1), Inches(4.2), Inches(11), Inches(0.6),
         [("github.com/dahai80 · fusion-office", {"size": 16, "color": RGBColor(0xD5, 0xE9, 0xFF)})])
    accent_bar(s, Inches(1.1), Inches(2.55), Inches(1.4), Inches(0.08), C["white"])

    out = ROOT / "Fusion-Master-PPTX.pptx"
    prs.save(out)
    # 主题级替换: 让母版/版式本身携带 Fusion 配色与字体
    tmp = out.with_suffix(".tmp.pptx")
    import zipfile
    with zipfile.ZipFile(out) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = THEME_XML.encode() if item.filename == "ppt/theme/theme1.xml" else zin.read(item.filename)
            zout.writestr(item, data)
    shutil.move(tmp, out)
    print(f"OK  {out}  slides={n}")


if __name__ == "__main__":
    build()
