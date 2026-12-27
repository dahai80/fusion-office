# Parses .pptx decks into structured JSON and writes slides back (issue #32).
# The parse shape follows fusion-rag's PPTX extraction: reading-order text
# frames per slide plus speaker notes, kept here as title/body/notes fields so
# consumers get the same content in structured form.

from __future__ import annotations

import logging
import zipfile
from io import BytesIO
from typing import Any
from xml.etree import ElementTree as ET

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.opc.package import OpcPackage
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from .markdown import parse_blocks

log = logging.getLogger(__name__)

EMPTY_DECK_WIDTH = Inches(10)
EMPTY_DECK_HEIGHT = Inches(7.5)

# python-pptx only opens the presentation main content type; a .ppsx
# slideshow package carries the slideshow variant but is still a deck.
SLIDESHOW_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.presentationml.slideshow.main+xml"
)


def _load_deck(content: bytes):
    try:
        return Presentation(BytesIO(content))
    except ValueError as error:
        if "not a PowerPoint file" not in str(error):
            raise
        package = OpcPackage.open(BytesIO(content))
        part = package.main_document_part
        if part.content_type != SLIDESHOW_CONTENT_TYPE:
            raise
        log.info("opened slideshow package (ppsx content type)")
        return part.presentation


def inspect_layouts(content: bytes) -> dict[str, Any]:
    # Layout inventory for an uploaded master (site export mapping): the
    # caller needs the template's REAL layout names to address slides, instead
    # of hardcoding English names that localized masters never match
    # (2026-12-27 user report: a Huawei master with Chinese layout names fell
    # back to the generic picker and every page landed on the cover layout).
    deck = _load_deck(content)
    layouts: list[dict[str, Any]] = []
    for index, layout in enumerate(deck.slide_layouts):
        has_title = False
        title_kind = ""
        has_content = False
        for placeholder in layout.placeholders:
            if not placeholder.has_text_frame:
                continue
            fmt = placeholder.placeholder_format
            if fmt.idx == 0:
                has_title = True
                title_kind = str(fmt.type).split(".")[-1].split(" ")[0]
            elif fmt.type in (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.VERTICAL_BODY):
                has_content = True
        layouts.append(
            {
                "index": index,
                "name": layout.name,
                "has_title": has_title,
                "title_kind": title_kind,
                "has_content": has_content,
            }
        )
    return {"layout_count": len(layouts), "layouts": layouts}


def _paragraph_lines(text_frame: Any) -> list[str]:
    lines: list[str] = []
    for paragraph in text_frame.paragraphs:
        line = "".join(run.text for run in paragraph.runs).strip()
        if line:
            lines.append(line)
    return lines


def _collect_text(shapes: Any, lines: list[str], skip: Any) -> None:
    for shape in shapes:
        if shape is skip or shape.shape_id == getattr(skip, "shape_id", None):
            continue
        if shape.has_text_frame:
            lines.extend(_paragraph_lines(shape.text_frame))
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            _collect_text(shape.shapes, lines, None)


def parse_deck(content: bytes) -> dict[str, Any]:
    deck = _load_deck(content)
    slides: list[dict[str, Any]] = []
    for index, slide in enumerate(deck.slides, start=1):
        title = ""
        title_shape = slide.shapes.title
        if title_shape is not None and title_shape.has_text_frame:
            title = title_shape.text_frame.text.strip()
        body: list[str] = []
        _collect_text(slide.shapes, body, title_shape)
        notes = ""
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
        slides.append({"index": index, "title": title, "body": body, "notes": notes})
        log.info(
            "slide %d: %d body lines, notes=%s",
            index,
            len(body),
            "yes" if notes else "no",
        )
    return {"slides": slides}


def _validate_slide_op(op: Any, position: int) -> None:
    if not isinstance(op, dict):
        # ValueError, not TypeError: the HTTP layer maps ValueError to a 422.
        raise ValueError(f"slides[{position}] must be a JSON object")  # noqa: TRY004
    if "index" in op and op["index"] is not None:
        index = op["index"]
        if not isinstance(index, int) or isinstance(index, bool) or index < 1:
            raise ValueError(f"slides[{position}].index must be a 1-based integer")
    _validate_position(op, position)
    for field in ("title", "notes"):
        if field in op and not isinstance(op[field], str):
            raise ValueError(f"slides[{position}].{field} must be a string")
    if "body" in op:
        body = op["body"]
        if not isinstance(body, list) or any(not isinstance(line, str) for line in body):
            raise ValueError(f"slides[{position}].body must be an array of strings")
    known = {"index", "position", "title", "body", "notes"}
    unknown = set(op) - known
    if unknown:
        raise ValueError(f"slides[{position}] has unknown fields: {sorted(unknown)}")


# Insertion position for appended slides (issue #102): 1-based slot in the
# final deck; missing/null keeps the append-at-end behavior.
def _validate_position(op: dict[str, Any], position: int) -> None:
    if "position" in op and op["position"] is not None:
        slot = op["position"]
        if not isinstance(slot, int) or isinstance(slot, bool) or slot < 1:
            raise ValueError(f"slides[{position}].position must be a 1-based integer")


def _move_slide(deck: Presentation, slot: int) -> None:
    # python-pptx idiom: add_slide appends, then reposition the fresh
    # sldId inside sldIdLst. slot was validated against the deck size by
    # the caller.
    sld_id_lst = deck.slides._sldIdLst
    added = list(sld_id_lst)[-1]
    sld_id_lst.remove(added)
    sld_id_lst.insert(slot - 1, added)


def _place_appended(
    deck: Presentation, op: dict[str, Any], position: int, total: int | None = None
) -> None:
    slot = op.get("position")
    if slot is None:
        return
    # total lets the caller state the final-deck size up front (template
    # slides drop after the loop, so the in-flight deck is bigger than the
    # final one when keep_template_slides is false).
    final = total if total is not None else len(deck.slides)
    if slot > final:
        raise ValueError(f"slides[{position}].position {slot} is beyond the deck ({final} slides)")
    _move_slide(deck, slot)


def _pick_layout(deck: Presentation) -> Any:
    # Prefer a layout with a real content placeholder (BODY/OBJECT/VERTICAL_BODY)
    # over one whose only non-title placeholder is a SUBTITLE — the first
    # title+body layout is often "Title Slide", and landing every op there
    # turned content pages into centered title pages (user report 2026-12-14).
    content_types = (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.VERTICAL_BODY)
    fallback: Any | None = None
    for layout in deck.slide_layouts:
        has_title = False
        has_content = False
        has_body = False
        for placeholder in layout.placeholders:
            if not placeholder.has_text_frame:
                continue
            fmt = placeholder.placeholder_format
            if fmt.idx == 0:
                has_title = True
                continue
            has_body = True
            if fmt.type in content_types:
                has_content = True
        if not has_title or not has_body:
            continue
        if fallback is None:
            fallback = layout
        if has_content:
            return layout
    return fallback or deck.slide_layouts[0]


def _set_title(slide: Any, title: str) -> None:
    title_shape = slide.shapes.title
    if title_shape is not None and title_shape.has_text_frame:
        title_shape.text_frame.text = title
        return
    box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(1))
    box.text_frame.text = title
    box.text_frame.paragraphs[0].font.size = Pt(28)


def _set_body(slide: Any, body: list[str]) -> None:
    frame = None
    title_shape = slide.shapes.title
    for placeholder in slide.placeholders:
        if title_shape is not None and placeholder.shape_id == title_shape.shape_id:
            continue
        if placeholder.has_text_frame:
            frame = placeholder.text_frame
            break
    if frame is None:
        top = Inches(1.4)
        box = slide.shapes.add_textbox(Inches(0.5), top, Inches(9), Inches(5))
        frame = box.text_frame
    frame.clear()
    if not body:
        return
    frame.paragraphs[0].text = body[0]
    for line in body[1:]:
        frame.add_paragraph().text = line


def _apply_op(slide: Any, op: dict[str, Any]) -> None:
    if "title" in op:
        _set_title(slide, op["title"])
    if "body" in op:
        _set_body(slide, op["body"])
    if "notes" in op:
        slide.notes_slide.notes_text_frame.text = op["notes"]


def write_deck(content: bytes | None, slides: list[dict[str, Any]]) -> bytes:
    if content:
        deck = Presentation(BytesIO(content))
    else:
        deck = Presentation()
        deck.slide_width = EMPTY_DECK_WIDTH
        deck.slide_height = EMPTY_DECK_HEIGHT
    for position, op in enumerate(slides):
        _validate_slide_op(op, position)
        if op.get("index") is not None:
            index = op["index"]
            if index > len(deck.slides):
                raise ValueError(
                    f"slides[{position}].index {index} is beyond the deck ({len(deck.slides)} slides)"
                )
            _apply_op(deck.slides[index - 1], op)
        else:
            slide = deck.slides.add_slide(_pick_layout(deck))
            _apply_op(slide, op)
            _place_appended(deck, op, position)
    output = BytesIO()
    deck.save(output)
    written = sanitize_package(output.getvalue())
    log.info("wrote pptx: %d slide ops, %d bytes out", len(slides), len(written))
    return written


# Template-based deck build (issue #95): open the uploaded master, append
# slides in order on the layout the op names (exact, then case-insensitive),
# fill title/body placeholders and notes. Unknown layout names fall back to
# the default title+content layout with a warning — fail-soft, never a 422
# for a cosmetic mismatch. Slide cloning is deliberately out of scope:
# python-pptx has no native clone and hand-copying slide XML is exactly the
# OOXML assembly this endpoint exists to avoid.
def _layout_by_name(deck: Presentation, name: str) -> Any | None:
    for layout in deck.slide_layouts:
        if layout.name == name:
            return layout
    lowered = name.lower()
    for layout in deck.slide_layouts:
        if (layout.name or "").lower() == lowered:
            return layout
    return None


def _validate_build_op(op: Any, position: int) -> None:
    if not isinstance(op, dict):
        raise ValueError(f"slides[{position}] must be a JSON object")  # noqa: TRY004
    if "layout" in op and not isinstance(op["layout"], str):
        raise ValueError(f"slides[{position}].layout must be a string")
    for field in ("title", "notes"):
        if field in op and not isinstance(op[field], str):
            raise ValueError(f"slides[{position}].{field} must be a string")
    if "body" in op:
        body = op["body"]
        if not isinstance(body, list) or any(not isinstance(line, str) for line in body):
            raise ValueError(f"slides[{position}].body must be an array of strings")
    known = {"layout", "position", "title", "body", "notes"}
    unknown = set(op) - known
    if unknown:
        raise ValueError(f"slides[{position}] has unknown fields: {sorted(unknown)}")
    _validate_position(op, position)


# Drop the template's own slides (master-export bug): the uploaded master is
# a style source, not content — a house deck carries dozens of example pages
# that must not ride along into the generated report. Idiom: drop the
# presentation->slide relationship and remove the sldId from sldIdLst;
# python-pptx's save serializes only rels-reachable parts, so the dropped
# slides, their notes and images vanish and Content_Types regenerates.
def _drop_slides(deck: Presentation, sld_ids: list[Any]) -> None:
    sld_id_lst = deck.slides._sldIdLst
    for sld_id in sld_ids:
        r_id = sld_id.get(qn("r:id"))
        if r_id:
            deck.part.drop_rel(r_id)
        sld_id_lst.remove(sld_id)
    log.info("build pptx: dropped %d template slides", len(sld_ids))


def build_deck(
    template: bytes, slides: list[dict[str, Any]], keep_template_slides: bool = False
) -> bytes:
    deck = Presentation(BytesIO(template))
    template_sld_ids: list[Any] = []
    if not keep_template_slides:
        # Capture the sldId elements before appending — _move_slide reorders
        # sldIdLst, so "the first N entries" is not stable, but the captured
        # element objects are.
        template_sld_ids = list(deck.slides._sldIdLst)
    for position, op in enumerate(slides):
        _validate_build_op(op, position)
        layout = None
        name = op.get("layout")
        if name is not None:
            layout = _layout_by_name(deck, name)
            if layout is None:
                log.warning("build pptx: layout %r not found in template, using default", name)
        slide = deck.slides.add_slide(layout or _pick_layout(deck))
        _apply_op(slide, op)
        if template_sld_ids:
            # Final deck = only the generated slides; validate against that.
            _place_appended(deck, op, position, total=len(slides))
        else:
            _place_appended(deck, op, position)
    if template_sld_ids:
        _drop_slides(deck, template_sld_ids)
    output = BytesIO()
    deck.save(output)
    written = sanitize_package(output.getvalue())
    log.info(
        "built pptx from template: %d slides, keep_template=%s, %d bytes out",
        len(slides),
        keep_template_slides,
        len(written),
    )
    return written


# Dual-region package sanitizer (issue #99): templates from real generation
# pipelines carry a `ppt/generated-content/` ghost tree next to the standard
# parts. A plain python-pptx round-trip re-saves ghost-region parts under the
# standard partnames, so the saved zip holds duplicate entries and the
# surviving copy can carry ghost-shaped rels (`../../../slideLayouts/...`)
# that PowerPoint rejects. Dedupe keeps the first occurrence (written in
# standard shape), drops the ghost tree and its [Content_Types].xml
# overrides, and dedupes overrides by PartName for the same reason.
GHOST_DIR = "ppt/generated-content/"


def _content_types_needs_fix(data: bytes) -> bool:
    root = ET.fromstring(data)
    seen: set[str] = set()
    for child in root:
        part_name = child.get("PartName")
        if part_name is None:
            continue
        if part_name.lstrip("/").startswith(GHOST_DIR):
            return True
        if part_name in seen:
            return True
        seen.add(part_name)
    return False


def _sanitize_content_types(data: bytes) -> bytes:
    root = ET.fromstring(data)
    seen: set[str] = set()
    removed_ghost = 0
    removed_dup = 0
    for child in list(root):
        part_name = child.get("PartName")
        if part_name is None:
            continue
        if part_name.lstrip("/").startswith(GHOST_DIR):
            root.remove(child)
            removed_ghost += 1
        elif part_name in seen:
            root.remove(child)
            removed_dup += 1
        else:
            seen.add(part_name)
    if removed_ghost or removed_dup:
        log.info(
            "sanitize pptx: removed %d ghost and %d duplicate content-type overrides",
            removed_ghost,
            removed_dup,
        )
    return ET.tostring(root, xml_declaration=True, encoding="UTF-8")


def sanitize_package(content: bytes) -> bytes:
    with zipfile.ZipFile(BytesIO(content)) as zin:
        infos = zin.infolist()
        names = [info.filename for info in infos]
        has_ghost = any(name.startswith(GHOST_DIR) for name in names)
        has_dup = len(names) != len(set(names))
        ct_needs_fix = False
        ct_info = None
        for info in infos:
            if info.filename == "[Content_Types].xml":
                ct_info = info
                break
        if ct_info is not None:
            ct_needs_fix = _content_types_needs_fix(zin.read(ct_info))
        if not has_ghost and not has_dup and not ct_needs_fix:
            return content
        log.info(
            "sanitize pptx: %d entries, %d duplicates, ghost tree present: %s, overrides need fix: %s",
            len(names),
            len(names) - len(set(names)),
            has_ghost,
            ct_needs_fix,
        )
        out = BytesIO()
        seen: set[str] = set()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in infos:
                name = info.filename
                if name.startswith(GHOST_DIR) or name in seen:
                    continue
                seen.add(name)
                # Read through the first occurrence's ZipInfo: read(name)
                # resolves the LAST duplicate, which is the ghost-shaped one.
                data = zin.read(info)
                if info is ct_info:
                    data = _sanitize_content_types(data)
                zout.writestr(info, data)
        return out.getvalue()


# Markdown write-back (#36): headings start slides, paragraphs fill the body,
# pipe tables render as pptx tables. Always regenerates a fresh deck, symmetric
# with fusion-artifacts-engine's markdown_to_pptx write-back path.
def write_deck_from_markdown(markdown: str) -> bytes:
    deck = Presentation()
    deck.slide_width = EMPTY_DECK_WIDTH
    deck.slide_height = EMPTY_DECK_HEIGHT
    slide = None
    body_frame = None
    body_used = False

    def new_slide(title_text: str) -> None:
        nonlocal slide, body_frame, body_used
        slide = deck.slides.add_slide(_pick_layout(deck))
        body_frame = None
        body_used = False
        _set_title(slide, title_text)
        title_shape = slide.shapes.title
        for placeholder in slide.placeholders:
            if title_shape is not None and placeholder.shape_id == title_shape.shape_id:
                continue
            if placeholder.has_text_frame:
                body_frame = placeholder.text_frame
                break

    def append_body(text: str) -> None:
        nonlocal body_used
        if body_frame is not None:
            if not body_used:
                body_frame.paragraphs[0].text = text
                body_used = True
            else:
                body_frame.add_paragraph().text = text
        elif slide is not None:
            box = slide.shapes.add_textbox(Inches(0.5), Inches(1.8), Inches(9), Inches(4.5))
            box.text_frame.text = text

    for block in parse_blocks(markdown):
        if block["kind"] == "heading":
            new_slide(block["text"])
        elif slide is None:
            new_slide("")
            if block["kind"] == "para":
                append_body(block["text"])
        elif block["kind"] == "para":
            append_body(block["text"])
        else:
            rows = block["rows"]
            columns = max(len(row) for row in rows)
            shape = slide.shapes.add_table(
                len(rows), columns, Inches(0.5), Inches(1.8), Inches(9), Inches(0.4 * len(rows))
            )
            for row_index, row in enumerate(rows):
                for column_index in range(columns):
                    shape.table.cell(row_index, column_index).text = (
                        row[column_index] if column_index < len(row) else ""
                    )
    if not deck.slides:
        new_slide("")
    output = BytesIO()
    deck.save(output)
    written = output.getvalue()
    log.info("wrote pptx from markdown: %d bytes out", len(written))
    return written
