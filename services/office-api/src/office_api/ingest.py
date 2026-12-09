# Section-addressed ingest (W1 of the consolidation plan): office files are
# parsed into markdown and split into addressable sections. Ported from
# artifacts-engine office_ingest.py parse side (write-back stays there until
# W6 cutover); section semantics follow section_index: docx=heading levels,
# xlsx=worksheets, pptx=slides.

from __future__ import annotations

import hashlib
import io
import logging
import re
import zipfile
from collections.abc import Iterator
from typing import Any

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook
from pptx import Presentation

log = logging.getLogger("office_api.ingest")

MAX_SHEET_ROWS = 500
MAX_SHEET_COLS = 64
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


def _md_escape_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ").strip()


def office_format(filename: str) -> str:
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix not in ("docx", "xlsx", "pptx"):
        raise ValueError(f"unsupported office format: {suffix or '(none)'}")
    return suffix


def parse_office_markdown(content: bytes, fmt: str) -> str:
    if fmt == "docx":
        markdown = _parse_docx(content)
    elif fmt == "xlsx":
        markdown = _parse_xlsx(content)
    else:
        markdown = _parse_pptx(content)
    log.info(
        "ingest parsed %s: %d chars, %d headings",
        fmt,
        len(markdown),
        len(HEADING_RE.findall(markdown)),
    )
    return markdown


def _parse_docx(content: bytes) -> str:
    document = Document(io.BytesIO(content))
    lines: list[str] = []
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:p"):
            para = Paragraph(child, document)
            text = para.text.strip()
            if not text:
                lines.append("")
                continue
            try:
                style = para.style.name or ""
            except Exception:  # noqa: BLE001
                style = ""
            m = re.match(r"^Heading (\d)$", style)
            if m:
                level = min(6, int(m.group(1)) + 1)
                lines.append(f"{'#' * level} {text}")
            else:
                lines.append(text)
        elif child.tag == qn("w:tbl"):
            table = Table(child, document)
            for row in table.rows:
                cells = [_md_escape_cell(c.text) for c in row.cells]
                lines.append("| " + " | ".join(cells) + " |")
            lines.append("")
    return "\n".join(lines).strip() + "\n"


def _parse_xlsx(content: bytes) -> str:
    workbook = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    lines: list[str] = []
    for sheet in workbook.worksheets:
        lines.append(f"## {sheet.title}")
        lines.append("")
        rows_written = 0
        for row in sheet.iter_rows(
            max_row=MAX_SHEET_ROWS, max_col=MAX_SHEET_COLS, values_only=True
        ):
            cells = [_md_escape_cell(v) for v in row]
            # read_only mode pads rows to max_col; trim trailing empties so the
            # markdown table width matches the sheet's real width.
            while cells and cells[-1] == "":
                cells.pop()
            if not cells:
                continue
            lines.append("| " + " | ".join(cells) + " |")
            if rows_written == 0:
                lines.append("|" + "---|" * len(cells))
            rows_written += 1
        if rows_written == 0:
            lines.append("(empty sheet)")
        elif rows_written >= MAX_SHEET_ROWS:
            lines.append(f"(truncated at {MAX_SHEET_ROWS} rows)")
        lines.append("")
    workbook.close()
    return "\n".join(lines).strip() + "\n"


def _parse_pptx(content: bytes) -> str:
    presentation = Presentation(io.BytesIO(content))
    lines: list[str] = []
    for idx, slide in enumerate(presentation.slides, start=1):
        # Title becomes the section heading so write-back restores it into the
        # title placeholder (artifacts-engine issue #131 semantics).
        title_text = ""
        title_shape_id = None
        if slide.shapes.title is not None:
            title_text = slide.shapes.title.text.strip()
            title_shape_id = slide.shapes.title.shape_id
        lines.append(f"## {title_text or f'Slide {idx}'}")
        lines.append("")
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False) or shape.shape_id == title_shape_id:
                continue
            for para in shape.text_frame.paragraphs:
                text = "".join(run.text for run in para.runs).strip()
                if text:
                    lines.append(text)
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def section_id(heading_path: list[str], ordinal: int) -> str:
    # Deterministic ID derived from heading path + ordinal so shadow comparison
    # (artifacts-engine OFFICE_INGEST_MODE=shadow) can diff field-by-field.
    key = "|".join(heading_path) + f"|{ordinal}"
    return "sec_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def iter_sections(markdown: str) -> Iterator[dict[str, Any]]:
    # Yields sections as they are completed so the streaming endpoint never
    # holds the full section list in memory.
    heading_path: list[str] = []
    body: list[str] = []
    started = False
    ordinal = 0
    for line in markdown.split("\n"):
        stripped = line.strip()
        m = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if m:
            if started:
                ordinal += 1
                yield {
                    "section_id": section_id(heading_path, ordinal),
                    "heading_path": list(heading_path),
                    "markdown": "\n".join(body).strip(),
                    "table_cells": _table_cells(body),
                }
            level = len(m.group(1))
            del heading_path[level - 1 :]
            heading_path.append(m.group(2))
            started = True
            body = []
        else:
            body.append(line)
    if started:
        ordinal += 1
        yield {
            "section_id": section_id(heading_path, ordinal),
            "heading_path": list(heading_path),
            "markdown": "\n".join(body).strip(),
            "table_cells": _table_cells(body),
        }


def _table_cells(body_lines: list[str]) -> list[list[str]]:
    # Markdown table rows (excluding separator lines) as parsed cells.
    cells: list[list[str]] = []
    for line in body_lines:
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            continue
        if "---" in stripped:
            continue
        cells.append([c.replace("\\|", "|").strip() for c in stripped.strip("|").split("|")])
    return cells


def validate_office(content: bytes, fmt: str) -> None:
    # Fail fast on corrupt archives before sectioning; 422 upstream maps this.
    probes = {
        "docx": (PackageNotFoundError, zipfile.BadZipFile),
        "xlsx": (zipfile.BadZipFile, ValueError),
        "pptx": (PackageNotFoundError, zipfile.BadZipFile),
    }
    try:
        if fmt == "xlsx":
            wb = load_workbook(io.BytesIO(content), read_only=True)
            wb.close()
        elif fmt == "pptx":
            Presentation(io.BytesIO(content))
        else:
            Document(io.BytesIO(content))
    except probes[fmt] as error:
        raise ValueError(f"invalid {fmt}: {error}") from error
