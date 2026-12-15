# Design tokens and safe-grid geometry for the deck compiler (spec module
# tokens.py). Canvas is 12.8 x 7.2 inches so a 150 DPI raster lands exactly
# on 1920x1080 pixels, keeping pixel telemetry coordinate-exact.
from __future__ import annotations

import sys

from pydantic import BaseModel, ConfigDict

SLIDE_W_IN = 12.8
SLIDE_H_IN = 7.2
SLIDE_W_EMU = int(SLIDE_W_IN * 914400)
SLIDE_H_EMU = int(SLIDE_H_IN * 914400)

MARGIN_X = 0.60
MARGIN_TOP = 0.36
CONTENT_W = SLIDE_W_IN - 2 * MARGIN_X
CONTENT_TOP = 1.45
CONTENT_BOTTOM = 6.10
CONTENT_H = CONTENT_BOTTOM - CONTENT_TOP
TAKEAWAY_TOP = 6.18
TAKEAWAY_H = 0.40
CITATION_TOP = 6.62
CITATION_H = 0.24
TITLE_TOP = 0.66
DIVIDER_Y = 1.34

FONT_SANS_ZH_DARWIN = "PingFang SC"
FONT_SANS_ZH_LINUX = "Noto Sans CJK SC"
FONT_SANS_EN = "Inter"
FONT_MONO = "JetBrains Mono"
DEFAULT_FONT_ZH = FONT_SANS_ZH_DARWIN if sys.platform == "darwin" else FONT_SANS_ZH_LINUX


def wcag_contrast(hex1: str, hex2: str) -> float:
    def _lum(h: str) -> float:
        rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    l1, l2 = _lum(hex1), _lum(hex2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


class ThemeTokens(BaseModel):
    model_config = ConfigDict(frozen=True)
    bg: str
    surface: str
    surface_alt: str
    border: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_soft: str
    positive: str
    positive_bg: str
    negative: str
    negative_bg: str
    warn: str
    warn_bg: str
    code_bg: str

    def with_accent(self, accent_hex: str) -> "ThemeTokens":
        return self.model_copy(update={"accent": accent_hex.lstrip("#").upper()})


THEME_REGISTRY: dict[str, ThemeTokens] = {
    "exec_light": ThemeTokens(
        bg="FFFFFF", surface="F8FAFC", surface_alt="F1F5F9", border="E2E8F0",
        text_primary="0F172A", text_secondary="334155", text_muted="64748B",
        accent="4F46E5", accent_soft="EEF2FF",
        positive="059669", positive_bg="ECFDF5",
        negative="DC2626", negative_bg="FEF2F2",
        warn="D97706", warn_bg="FFFBEB", code_bg="F1F5F9",
    ),
    "tech_dark": ThemeTokens(
        bg="0F172A", surface="1E293B", surface_alt="162032", border="334155",
        text_primary="F1F5F9", text_secondary="CBD5E1", text_muted="94A3B8",
        accent="38BDF8", accent_soft="0C4A6E",
        positive="34D399", positive_bg="064E3B",
        negative="F87171", negative_bg="7F1D1D",
        warn="FBBF24", warn_bg="78350F", code_bg="111827",
    ),
    "academic_clean": ThemeTokens(
        bg="FAFAF8", surface="F5F5F0", surface_alt="EEEEE6", border="E7E5E4",
        text_primary="1C1917", text_secondary="44403C", text_muted="78716C",
        accent="0F766E", accent_soft="CCFBF1",
        positive="15803D", positive_bg="F0FDF4",
        negative="9F1239", negative_bg="FFF1F2",
        warn="A16207", warn_bg="FEFCE8", code_bg="F5F5F4",
    ),
}


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
