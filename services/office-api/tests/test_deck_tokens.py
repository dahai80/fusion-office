import sys

from office_api.deck_tokens import (
    CITATION_TOP,
    CONTENT_BOTTOM,
    CONTENT_H,
    CONTENT_TOP,
    DEFAULT_FONT_ZH,
    MARGIN_TOP,
    MARGIN_X,
    SLIDE_H_IN,
    SLIDE_W_IN,
    TAKEAWAY_TOP,
    THEME_REGISTRY,
    ThemeTokens,
    wcag_contrast,
)


def test_canvas_constants_150dpi_1to1():
    assert SLIDE_W_IN == 12.8 and SLIDE_H_IN == 7.2
    assert round(SLIDE_W_IN * 150) == 1920 and round(SLIDE_H_IN * 150) == 1080


def test_safe_margin_ge_4pct():
    assert MARGIN_X >= SLIDE_W_IN * 0.04
    assert MARGIN_TOP >= SLIDE_H_IN * 0.04


def test_content_band_within_canvas():
    assert CONTENT_TOP == 1.45 and CONTENT_BOTTOM == 6.10
    assert CONTENT_H == CONTENT_BOTTOM - CONTENT_TOP
    assert TAKEAWAY_TOP + 0.40 < CITATION_TOP
    assert CITATION_TOP + 0.24 <= SLIDE_H_IN * 0.96


def test_theme_registry_slots():
    slots = {
        "bg", "surface", "surface_alt", "border", "text_primary", "text_secondary",
        "text_muted", "accent", "accent_soft", "positive", "positive_bg",
        "negative", "negative_bg", "warn", "warn_bg", "code_bg",
    }
    assert set(THEME_REGISTRY) == {"exec_light", "tech_dark", "academic_clean"}
    for tok in THEME_REGISTRY.values():
        assert isinstance(tok, ThemeTokens)
        assert set(tok.model_dump()) == slots


def test_spec_bg_colors():
    assert THEME_REGISTRY["tech_dark"].bg == "0F172A"
    assert THEME_REGISTRY["exec_light"].bg == "FFFFFF"
    assert THEME_REGISTRY["academic_clean"].bg == "FAFAF8"


def test_accent_wcag_all_themes():
    for tok in THEME_REGISTRY.values():
        assert wcag_contrast(tok.accent, tok.bg) >= 4.5


def test_with_accent_override():
    tok = THEME_REGISTRY["tech_dark"].with_accent("#22D3EE")
    assert tok.accent == "22D3EE"
    assert tok.bg == THEME_REGISTRY["tech_dark"].bg


def test_platform_font():
    expected = "PingFang SC" if sys.platform == "darwin" else "Noto Sans CJK SC"
    assert DEFAULT_FONT_ZH == expected
