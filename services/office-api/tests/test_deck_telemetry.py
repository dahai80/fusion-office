import io

from PIL import Image, ImageDraw

from office_api.deck_telemetry import compute_visual_telemetry


def _png(painter) -> bytes:
    img = Image.new("RGB", (1920, 1080), (15, 23, 42))
    painter(img)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_pure_background_full_whitespace():
    data = _png(lambda img: None)
    tel = compute_visual_telemetry(data, bg_rgb=(15, 23, 42), full_bleed=False)
    assert tel["whitespace_ratio"] == 1.0
    assert tel["margin_violation"] is False


def test_center_block_ratio_and_no_violation():
    def painter(img):
        ImageDraw.Draw(img).rectangle((480, 270, 1440, 810), fill=(200, 60, 60))
    tel = compute_visual_telemetry(_png(painter), bg_rgb=(15, 23, 42), full_bleed=False)
    assert abs(tel["whitespace_ratio"] - 0.75) < 0.01
    assert tel["margin_violation"] is False


def test_top_intrusion_flags_violation():
    def painter(img):
        for x in range(900, 1000):
            for y in range(10, 25):
                img.putpixel((x, y), (200, 60, 60))
    tel = compute_visual_telemetry(_png(painter), bg_rgb=(15, 23, 42), full_bleed=False)
    assert tel["margin_violation"] is True


def test_full_bleed_exempt_from_margin():
    def painter(img):
        for x in range(900, 1000):
            for y in range(10, 25):
                img.putpixel((x, y), (200, 60, 60))
    tel = compute_visual_telemetry(_png(painter), bg_rgb=(15, 23, 42), full_bleed=True)
    assert tel["margin_violation"] is False


def test_shape_defaults_present():
    tel = compute_visual_telemetry(_png(lambda img: None), bg_rgb=(15, 23, 42), full_bleed=False,
                                   overlap_pairs=2, min_font=9.0)
    assert tel["estimated_overlap_pairs"] == 2
    assert tel["min_rendered_font_pt"] == 9.0
