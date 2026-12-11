#!/usr/bin/env python3
"""一键重生成 templates/ 下的四件套母板（从根目录 fusion-tokens.json）。
Linux 上若需内嵌 CJK 字体, 先跑 make_fonts.py（产物被 .gitignore 忽略）。"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENS = ["generate_pptx.py", "generate_docx.py", "generate_xlsx.py", "generate_pdf.py"]
MASTERS = ["Fusion-Master-PPTX.pptx", "Fusion-Master-DOCX.docx",
           "Fusion-Master-XLSX.xlsx", "Fusion-Master-PDF.pdf"]

failed = []
for g in GENS:
    r = subprocess.run([sys.executable, str(Path(__file__).parent / g)])
    if r.returncode != 0:
        failed.append(g)

print()
ok = True
for f in MASTERS:
    p = ROOT / f
    if p.exists():
        print(f"  {f:36} {p.stat().st_size/1024:8.1f} KB")
    else:
        ok = False
        print(f"  {f:36} MISSING")
if failed:
    sys.exit(f"FAILED: {failed}")
print("ALL OK" if ok else "INCOMPLETE")
sys.exit(0 if ok else 1)
