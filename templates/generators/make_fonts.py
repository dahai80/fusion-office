#!/usr/bin/env python3
"""把系统 Noto Sans CJK (CFF/OTC, reportlab 不支持) 转成 TrueType 存到 fonts/。
macOS 上有 PingFang 可跳过本脚本。"""
from fontTools.ttLib import TTFont, newTable
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from pathlib import Path
import time

SRCS = [
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "NotoSansCJKsc-Regular.ttf"),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "NotoSansCJKsc-Bold.ttf"),
]
OUT = Path(__file__).resolve().parent / "fonts"
SUBFONT = 2  # SC 子字体


def otf_to_ttf(src, dst):
    t0 = time.time()
    f = TTFont(src, fontNumber=SUBFONT)
    glyph_order = f.getGlyphOrder()
    glyf = newTable("glyf"); glyf.glyphOrder = glyph_order; glyf.glyphs = {}
    gs = f.getGlyphSet()
    for name in glyph_order:
        pen = TTGlyphPen(gs)
        gs[name].draw(Cu2QuPen(pen, 1.0, reverse_direction=True))
        glyf.glyphs[name] = pen.glyph()
    for tag in ("CFF ", "VORG"):
        if tag in f: del f[tag]
    f["glyf"] = glyf
    f["loca"] = newTable("loca")
    maxp = f["maxp"]; maxp.tableVersion = 0x00010000
    for attr in ("maxPoints", "maxContours", "maxCompositePoints", "maxCompositeContours",
                 "maxComponentElements", "maxComponentDepth", "maxZones", "maxTwilightPoints",
                 "maxStorage", "maxFunctionDefs", "maxInstructionDefs", "maxStackElements",
                 "maxSizeOfInstructions"):
        setattr(maxp, attr, 0)
    maxp.maxZones = 1
    f["post"].formatType = 3.0
    f.sfntVersion = "\x00\x01\x00\x00"
    f.save(dst)
    print(f"{dst}  {Path(dst).stat().st_size/1e6:.1f} MB  {time.time()-t0:.0f}s")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for src, name in SRCS:
        if Path(src).exists():
            otf_to_ttf(src, OUT / name)
