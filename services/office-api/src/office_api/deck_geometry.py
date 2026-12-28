# Deterministic geometry helpers for the deck solver (spec module geometry.py):
# bbox collision with a border-kissing tolerance, text height estimation from
# first principles (CJK/ASCII width weights), and the auto-shrink font ladder.
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

TOLERANCE_IN = 0.02
LINE_SPACING = 1.25
PAD_Y = 0.08
ASCII_W = 0.56
CJK_W = 1.02

log = logging.getLogger("office_api.deck_geometry")


@dataclass(frozen=True)
class BBox:
    x: float
    y: float
    w: float
    h: float

    def intersection_area(self, other: BBox) -> float:
        ox = min(self.x + self.w, other.x + other.w) - max(self.x, other.x)
        oy = min(self.y + self.h, other.y + other.h) - max(self.y, other.y)
        if ox <= TOLERANCE_IN or oy <= TOLERANCE_IN:
            return 0.0
        return round(ox * oy, 3)


def visual_units(text: str) -> float:
    # ASCII glyphs are roughly half a CJK em square wide.
    return sum(ASCII_W if ord(ch) < 0x2E80 else CJK_W for ch in text)


def estimate_wrapped_height_in(text: str, font_pt: float, box_width: float) -> float:
    usable = max(box_width - 0.14, 0.4)
    char_w = font_pt / 72.0
    per_line = max(int(usable / char_w), 1)
    lines = 0
    for para in text.split("\n"):
        units = visual_units(para)
        lines += max(1, math.ceil(units / per_line))
    line_h = char_w * CJK_W * LINE_SPACING
    return round(lines * line_h + PAD_Y, 4)


def fit_font_pt(
    text: str, box_width: float, box_height: float,
    start_pt: float, min_pt: float, auto_shrink: bool,
) -> tuple[float, float]:
    # Half-point steps down until the estimated wrapped height fits the slot
    # or the floor is reached; without auto_shrink the start size is kept and
    # overflow becomes the linter's problem.
    pt = start_pt
    if not auto_shrink:
        return pt, estimate_wrapped_height_in(text, pt, box_width)
    while pt > min_pt:
        est = estimate_wrapped_height_in(text, pt, box_width)
        if est <= box_height:
            return pt, est
        pt = round(pt - 0.5, 2)
    return min_pt, estimate_wrapped_height_in(text, min_pt, box_width)


class SlideBBoxTracker:
    def __init__(self, slide_id: str, page_index: int, tolerance: float = TOLERANCE_IN) -> None:
        self.slide_id = slide_id
        self.page_index = page_index
        self.tolerance = tolerance
        self._boxes: list[tuple[BBox, float]] = []
        self._text_overflows: list[dict] = []
        self.min_font_pt = 99.0

    def register(self, box: BBox, font_pt: float = 12.0) -> None:
        self._boxes.append((box, font_pt))
        self.min_font_pt = min(self.min_font_pt, font_pt)

    def register_text(self, box: BBox, font_pt: float, text: str) -> None:
        self.min_font_pt = min(self.min_font_pt, font_pt)
        if box.y < 6.10 and estimate_wrapped_height_in(text, font_pt, box.w) > box.h + 0.02:
            log.error("slide %s text exceeds box height: %.3f required, %.3f available", self.slide_id, estimate_wrapped_height_in(text, font_pt, box.w), box.h)
            self._text_overflows.append({
                "code": "E_FONT_BELOW_FLOOR", "severity": "error",
                "slide_id": self.slide_id, "page_index": self.page_index,
                "json_path": "$.body", "actual": estimate_wrapped_height_in(text, font_pt, box.w), "limit": box.h,
                "message": "Text requires more height than its allocated box",
                "fix_hint": "Shorten the copy or split the content across slides",
            })

    def detect_overlaps(self) -> list[dict]:
        diags: list[dict] = []
        for i in range(len(self._boxes)):
            for j in range(i + 1, len(self._boxes)):
                area = self._boxes[i][0].intersection_area(self._boxes[j][0])
                if area <= 0:
                    continue
                diags.append({
                    "code": "E_RENDER_OVERLAP",
                    "severity": "error",
                    "slide_id": self.slide_id,
                    "page_index": self.page_index,
                    "json_path": "$.body",
                    "actual": area,
                    "limit": 0,
                    "message": f"bounding boxes {i} and {j} intersect by {area} sq in",
                    "fix_hint": "Trim copy or split the page via patch_slide insert_after",
                })
        return diags

    def detect_overflow(self) -> list[dict]:
        for i, (box, _font_pt) in enumerate(self._boxes):
            if box.y < 6.10 and box.y + box.h > 6.12:
                log.error("slide %s content box %d exceeds bottom boundary: %.3f", self.slide_id, i, box.y + box.h)
                self._text_overflows.append({
                    "code": "E_FONT_BELOW_FLOOR", "severity": "error",
                    "slide_id": self.slide_id, "page_index": self.page_index,
                    "json_path": "$.body", "actual": round(box.y + box.h, 4), "limit": 6.10,
                    "message": f"content box {i} extends below the safe content area",
                    "fix_hint": "Shorten the copy or split the content across slides",
                })
        return list(self._text_overflows)
