# Fusion Office 母板（Master Templates）

Office 全系列统一母板 —— 一套设计令牌（`fusion-tokens.json`），四种载体。
品牌语言与 [fusion-design](https://github.com/dahai80/fusion-design) 对齐：主题蓝 `#0071E3`、
墨色 `#0F172A`、PingFang SC / Helvetica Neue。

## Files

| 文件 | 角色 |
| --- | --- |
| `Fusion-Master-PPTX.pptx` | 官方参考母板。`services/office-api` 的 `POST /v1/pptx/build` 即以它为模板契约（layout 名精确匹配，见该端点的匹配规则）；`tests/test_master_templates.py` 钉住兼容性 |
| `Fusion-Master-DOCX.docx` | 文档模板：样式表（Title/H1–H3/Normal/Fusion Quote/Fusion Caption）+ 封面 + TOC 域 + 表格规范 + 页眉页脚页码域 |
| `Fusion-Master-XLSX.xlsx` | 工作簿模板：4 工作表、NamedStyle、冻结窗格/筛选/汇总公式/图表/打印页脚 |
| `Fusion-Master-PDF.pdf` | PDF 模板：封面页 + 正文页模板（页眉横线/页脚页码），内嵌 Noto Sans CJK |
| `fusion-tokens.json` | 唯一事实来源。改令牌后重跑生成器，四个文件同步更新 |

## Regeneration

生成器就在本目录 `generators/` 下，单一令牌源 `fusion-tokens.json` →
python-pptx / python-docx / openpyxl / reportlab：

```bash
pip install python-pptx python-docx openpyxl reportlab fonttools
python3 generators/generate_all.py   # 直接重写本目录四件套
```

Linux 上 reportlab 不吃 CFF 轮廓的 Noto OTC，需要内嵌 CJK 时先跑
`python3 generators/make_fonts.py`（产物 `generators/fonts/` 已 gitignore）；
macOS 自动探测 PingFang，无需此步。

`tests/test_master_templates.py` 会在 office-api 侧验证：四件可被各自库无损打开、
PPTX 主题携带 Fusion 配色、master deck 能走通 `build_deck` 全流程。

## Consumers

- `services/office-api`：`/v1/pptx/build` 的 reference master（调用方 upload 或本地读取本目录）。
- 各浏览器应用的「新建文件」种子与 AI 生成默认样式（后续 issue）。
