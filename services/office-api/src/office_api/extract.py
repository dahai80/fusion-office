# Office-file text extraction (issue #93): the capability fusion-site's
# attachment route used to implement locally with JSZip, deposited here so
# the site becomes a thin proxy. Contract mirrors the site's working
# implementation: {name, chars, truncated, outline, text} plus pages[] for
# the site's paged chat reads (outline + first page per turn, more on
# demand). xlsx is shared-strings-only in v1, matching the reference.

from __future__ import annotations

import io
import logging
import xml.etree.ElementTree as ET
import zipfile

from .docx import parse_document
from .pptx import parse_deck

logger = logging.getLogger("office_api.extract")

PAGE_CHARS = 4000
MAX_TEXT_CHARS = 50000
OUTLINE_LINE_CHARS = 60

_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_SST = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

MIME_BY_EXT = {
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class UnsupportedFormat(ValueError):
    pass


def detect_format(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in MIME_BY_EXT:
        raise UnsupportedFormat(f"unsupported format: {ext or '(none)'}; expected pptx/docx/xlsx")
    return ext


def _clip(text: str, first: int = 0) -> str:
    return text[first : first + OUTLINE_LINE_CHARS]


def extract_pptx(content: bytes) -> tuple[str, list[str]]:
    deck = parse_deck(content)
    sections: list[str] = []
    outline: list[str] = []
    for slide in deck["slides"]:
        lines = [slide.get("title") or ""] + [str(line) for line in slide.get("body") or []]
        body = "\n".join(line for line in lines if line).strip()
        sections.append(f"## Slide {slide['index']}\n{body}".rstrip())
        outline.append(_clip(body.replace("\n", " ")))
    return "\n\n".join(sections), outline


def extract_docx(content: bytes) -> tuple[str, list[str]]:
    doc = parse_document(content)
    paragraphs = [block["text"] for block in doc["blocks"] if block["kind"] in ("heading", "para")]
    text = "\n".join(paragraphs).strip()
    outline = [_clip(line) for line in paragraphs[:20]]
    return text, outline


def extract_xlsx(content: bytes) -> tuple[str, list[str]]:
    # Shared strings only (v1, matching the site reference): cell values,
    # formulas and layout are the parse endpoint's job (/v1/xlsx/parse).
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        if "xl/sharedStrings.xml" not in zf.namelist():
            return "", []
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
        strings = [
            "".join(t.text or "" for t in si.iter(f"{{{_NS_SST}}}t"))
            for si in root.findall(f"{{{_NS_SST}}}si")
        ]
    text = "\n".join(s for s in strings if s).strip()
    outline = [_clip(line) for line in text.splitlines()[:20]]
    return text, outline


EXTRACTORS = {"pptx": extract_pptx, "docx": extract_docx, "xlsx": extract_xlsx}


def extract_text(content: bytes, fmt: str, name: str) -> dict[str, object]:
    text, outline = EXTRACTORS[fmt](content)
    truncated = len(text) > MAX_TEXT_CHARS
    if truncated:
        text = text[:MAX_TEXT_CHARS]
        logger.info("extract %s: text clipped at %d chars", name, MAX_TEXT_CHARS)
    pages = [
        {"index": i + 1, "text": text[start : start + PAGE_CHARS]}
        for i, start in enumerate(range(0, len(text), PAGE_CHARS))
    ]
    return {
        "name": name,
        "chars": len(text),
        "truncated": truncated,
        "outline": outline,
        "text": text,
        "pages": pages,
    }
