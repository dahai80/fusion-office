# Pillow-based deterministic pixel telemetry (spec module telemetry.py):
# zero NumPy/OpenCV, one page in a few milliseconds. whitespace_ratio counts
# non-background foreground pixels; margin_violation scans the four 4% safe
# margin bands for foreground above the noise threshold. This is the data
# source for GATE_VISUAL and the one-vote veto over VLM scores.
from __future__ import annotations

import io
import logging

from PIL import Image, ImageChops

log = logging.getLogger("office_api.deck_telemetry")

BG_TOLERANCE = 14
SAFE_MARGIN_PCT = 0.04
MARGIN_NOISE_THRESHOLD = 0.004


def _fg_mask(img: Image.Image, bg_rgb: tuple[int, int, int]) -> Image.Image:
    bg_img = Image.new("RGB", img.size, bg_rgb)
    diff = ImageChops.difference(img, bg_img)
    gray = diff.convert("L")
    return gray.point(lambda p: 255 if p > BG_TOLERANCE else 0)


def compute_visual_telemetry(
    png_bytes: bytes,
    bg_rgb: tuple[int, int, int],
    full_bleed: bool,
    overlap_pairs: int = 0,
    min_font: float = 12.0,
) -> dict:
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    w, h = img.size
    mask = _fg_mask(img, bg_rgb)
    hist = mask.histogram()
    fg_pixels = hist[255] if len(hist) > 255 else 0
    total = w * h
    whitespace_ratio = round(1.0 - fg_pixels / total, 4)

    margin_violation = False
    if not full_bleed:
        band_w = max(int(w * SAFE_MARGIN_PCT), 1)
        band_h = max(int(h * SAFE_MARGIN_PCT), 1)
        bands = [
            mask.crop((0, 0, w, band_h)),
            mask.crop((0, h - band_h, w, h)),
            mask.crop((0, 0, band_w, h)),
            mask.crop((w - band_w, 0, w, h)),
        ]
        band_total = sum(b.size[0] * b.size[1] for b in bands)
        band_fg = sum(b.histogram()[255] for b in bands)
        if band_total and band_fg / band_total > MARGIN_NOISE_THRESHOLD:
            margin_violation = True

    tel = {
        "whitespace_ratio": whitespace_ratio,
        "margin_violation": margin_violation,
        "estimated_overlap_pairs": overlap_pairs,
        "min_rendered_font_pt": min_font,
    }
    log.info("visual telemetry: ws=%.4f margin_violation=%s overlaps=%d min_font=%.1f",
             whitespace_ratio, margin_violation, overlap_pairs, min_font)
    return tel
