#!/usr/bin/env python3
"""Fusion Office 母板 — XLSX 生成器
产出: dist/Fusion-Master-XLSX.xlsx
- 封面工作表 / 数据录入规范 / 报表示例 / 设计令牌速查
- 命名样式 (NamedStyle) 全表复用, 打印页眉页脚与冻结窗格
"""
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, NamedStyle
from openpyxl.chart import BarChart, Reference
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
T = json.loads((ROOT / "fusion-tokens.json").read_text())
C = {k: v.lstrip("#") for k, v in T["color"].items()}

thin = Side(style="thin", color=C["border"])
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)


def named_styles(wb):
    def add(name, **kw):
        s = NamedStyle(name=name)
        for k, v in kw.items(): setattr(s, k, v)
        wb.add_named_style(s)

    add("FusionTitle", font=Font(name=T["font"]["latinBody"], size=20, bold=True, color=C["ink"]),
        alignment=Alignment(vertical="center"))
    add("FusionSub", font=Font(size=11, color=C["primary"]))
    add("FusionH", font=Font(size=10.5, bold=True, color=C["white"]),
        fill=PatternFill("solid", fgColor=C["primary"]),
        alignment=Alignment(horizontal="center", vertical="center"), border=BORDER)
    add("FusionCell", font=Font(size=10.5, color=C["ink"]), border=BORDER,
        alignment=Alignment(vertical="center"))
    add("FusionCellAlt", font=Font(size=10.5, color=C["ink"]), border=BORDER,
        fill=PatternFill("solid", fgColor=C["surface"]), alignment=Alignment(vertical="center"))
    add("FusionNum", font=Font(size=10.5, color=C["ink"]), border=BORDER,
        alignment=Alignment(horizontal="right", vertical="center"), number_format="#,##0.00")
    add("FusionNote", font=Font(size=9, color=C["slateLight"]))


def sheet_cover(wb):
    ws = wb.active; ws.title = "封面"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 40
    ws["B3"] = "Fusion Office 全系列母板"; ws["B3"].style = "FusionTitle"
    ws["B4"] = "XLSX 模板 · 统一设计令牌 · 2026-12"; ws["B4"].style = "FusionSub"
    for r in range(6, 10):
        for col in "BCD":
            ws[f"{col}{r}"].fill = PatternFill("solid", fgColor=C["primary"]) if r == 6 else PatternFill("solid", fgColor=C["surface"])
    ws["B12"] = "包含工作表"; ws["B12"].font = Font(bold=True, size=12, color=C["ink"])
    for i, (name, desc) in enumerate([
        ("数据录入", "列宽 / 表头 / 冻结窗格规范"),
        ("报表示例", "汇总公式 + 柱状图"),
        ("设计令牌", "颜色 / 字号速查"),
    ]):
        r = 13 + i * 2
        ws[f"B{r}"] = name; ws[f"B{r}"].style = "FusionCell"
        ws[f"C{r}"] = desc; ws[f"C{r}"].style = "FusionCell"
    ws["B20"] = "Fusion · Local-first · Apple Silicon · Zero cloud"; ws["B20"].style = "FusionNote"


def sheet_data(wb):
    ws = wb.create_sheet("数据录入")
    ws.sheet_view.showGridLines = False
    heads = ["日期", "模块", "指标", "数值", "备注"]
    widths = [14, 18, 22, 12, 30]
    for j, (h, w) in enumerate(zip(heads, widths), start=1):
        c = ws.cell(row=1, column=j, value=h); c.style = "FusionH"
        ws.column_dimensions[get_column_letter(j)].width = w
    data = [
        ["2026-12-01", "fusion-mlx", "tok/s (2-bit)", 48.5, "DFlash2 开启"],
        ["2026-12-02", "fusion-mlx", "tok/s (base)", 18.5, "fp16 基线"],
        ["2026-12-03", "fusion-harness", "用例通过", 79, "79/79 PASS"],
        ["2026-12-04", "fusion-gateway", "P99 延迟(ms)", 12.4, "KV 前缀亲和"],
    ]
    for i, row in enumerate(data, start=2):
        for j, v in enumerate(row, start=1):
            c = ws.cell(row=i, column=j, value=v)
            c.style = "FusionNum" if j == 4 else ("FusionCellAlt" if i % 2 == 0 else "FusionCell")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:E{len(data)+1}"
    ws.print_title_rows = "1:1"
    ws.oddHeaderFooter = None


def sheet_report(wb):
    ws = wb.create_sheet("报表示例")
    ws.sheet_view.showGridLines = False
    ws["A1"] = "优化叠加性能报表"; ws["A1"].style = "FusionTitle"
    ws["A2"] = "单位: tok/s"; ws["A2"].style = "FusionNote"
    heads = ["优化阶段", "tok/s", "环比增益"]
    for j, h in enumerate(heads, start=1):
        c = ws.cell(row=4, column=j, value=h); c.style = "FusionH"
    rows = [("base", 5.0), ("GEMM", 3.2), ("attn+ffn", 5.5),
            ("attn+ffn+mlp", 7.1), ("+kv", 9.1), ("+quant", 12.9)]
    for i, (k, v) in enumerate(rows, start=5):
        ws.cell(row=i, column=1, value=k).style = "FusionCell"
        ws.cell(row=i, column=2, value=v).style = "FusionNum"
        if i == 5:
            ws.cell(row=i, column=3, value="—").style = "FusionCell"
        else:
            c = ws.cell(row=i, column=3, value=f"=(B{i}-B{i-1})/B{i-1}")
            c.style = "FusionNum"; c.number_format = "+0.0%;-0.0%"
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 12

    ch = BarChart(); ch.type = "col"; ch.title = None; ch.legend = None
    ch.add_data(Reference(ws, min_col=2, min_row=4, max_row=4 + len(rows)), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=5, max_row=4 + len(rows)))
    ch.height, ch.width = 8, 16
    s = ch.series[0]
    s.graphicalProperties.solidFill = C["primary"]
    ws.add_chart(ch, "E4")

    ws.page_setup.orientation = "landscape"
    ws.oddFooter.center.text = "Fusion 母板 · 第 &P 页 / 共 &N 页"
    ws.oddFooter.center.size, ws.oddFooter.center.color = 9, "475569"


def sheet_tokens(wb):
    ws = wb.create_sheet("设计令牌")
    ws.sheet_view.showGridLines = False
    ws["A1"] = "设计令牌速查"; ws["A1"].style = "FusionTitle"
    heads = ["令牌", "色值", "色样", "用途"]
    for j, h in enumerate(heads, start=1):
        c = ws.cell(row=3, column=j, value=h); c.style = "FusionH"
    usage = {
        "primary": "主色: 标题强调 / 表头 / 图表主色",
        "sky": "副色: 封面副标题、第二数据系列",
        "green": "正向: 增长、通过",
        "orange": "警示: 中等风险",
        "purple": "第四数据系列",
        "red": "负向: 下降、失败",
        "ink": "正文与标题墨色",
        "slate": "辅助说明",
        "slateLight": "页眉页脚、注释",
        "surface": "隔行底色 / 卡片底",
    }
    for i, key in enumerate(usage, start=4):
        ws.cell(row=i, column=1, value=key).style = "FusionCell"
        ws.cell(row=i, column=2, value=T["color"][key]).style = "FusionCell"
        ws.cell(row=i, column=3).fill = PatternFill("solid", fgColor=C[key])
        ws.cell(row=i, column=4, value=usage[key]).style = "FusionCell"
    ws.column_dimensions["A"].width = 14; ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 8; ws.column_dimensions["D"].width = 40


def build():
    wb = Workbook()
    named_styles(wb)
    sheet_cover(wb)
    sheet_data(wb)
    sheet_report(wb)
    sheet_tokens(wb)
    wb.properties.title = "Fusion Office Master XLSX"
    wb.properties.creator = "Fusion"
    out = ROOT / "Fusion-Master-XLSX.xlsx"
    wb.save(out)
    print(f"OK  {out}")


if __name__ == "__main__":
    build()
