# MS-Project write-back (issue #103): a task table -> MS-Project XML
# interchange (MSPDI). `.mpp` is a closed binary format, so the honest v1
# target is the fully specified XML interchange that Project, LibreOffice
# and Gantt tools import. Input mirrors the xlsx write contract: a markdown
# pipe table; recognized headers are task/任务, start/开始,
# duration/工期 (days), deps/依赖/predecessors.

from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime

from .markdown import parse_blocks

logger = logging.getLogger("office_api.mppx_write")

NS = "http://schemas.microsoft.com/project"

_HEADER_ALIASES = {
    "name": ("name", "task", "任务", "名称"),
    "start": ("start", "开始", "开始时间"),
    "duration": ("duration", "工期", "days"),
    "deps": ("deps", "dependency", "dependencies", "predecessors", "依赖", "前置"),
}


def _column_index(headers: list[str], key: str) -> int | None:
    aliases = _HEADER_ALIASES[key]
    for index, header in enumerate(headers):
        if header.strip().lower() in aliases:
            return index
    return None


def _parse_start(value: str) -> str:
    text = value.strip()
    if not text:
        return ""
    for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, pattern).strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue
    raise ValueError(f"unparseable start date: {value!r} (expected YYYY-MM-DD)")


def _parse_days(value: str) -> int:
    text = value.strip().lower()
    match = re.search(r"\d+", text)
    if not match:
        return 1
    return int(match.group())


def _parse_deps(value: str, count: int) -> list[int]:
    deps: list[int] = []
    for token in re.split(r"[,;\s]+", value.strip()):
        if not token:
            continue
        number = int(re.sub(r"\D", "", token) or 0)
        if not 1 <= number <= count:
            raise ValueError(f"predecessor {number} is outside the task list (1..{count})")
        if number not in deps:
            deps.append(number)
    return deps


def _tasks_from_markdown(markdown: str) -> list[dict[str, object]]:
    tables = [block for block in parse_blocks(markdown) if block["kind"] == "table"]
    if not tables:
        raise ValueError("markdown must contain a pipe table of tasks")
    table = tables[0]
    # parse_blocks tables carry the header as their first row, not a
    # separate "headers" key.
    headers = table["rows"][0]
    # Drop empty rows up front so predecessor numbers and task UIDs share
    # one indexing space.
    rows = [row for row in table["rows"][1:] if any(cell.strip() for cell in row)]
    name_at = _column_index(headers, "name")
    if name_at is None:
        name_at = 0
    start_at = _column_index(headers, "start")
    duration_at = _column_index(headers, "duration")
    deps_at = _column_index(headers, "deps")
    tasks: list[dict[str, object]] = []
    for row in rows:
        tasks.append(
            {
                "name": row[name_at].strip() if name_at < len(row) else "",
                "start": _parse_start(row[start_at])
                if start_at is not None and start_at < len(row)
                else "",
                "days": _parse_days(row[duration_at])
                if duration_at is not None and duration_at < len(row)
                else 1,
                "deps": _parse_deps(row[deps_at], len(rows))
                if deps_at is not None and deps_at < len(row)
                else [],
            }
        )
    return tasks


def _sub(parent: ET.Element, tag: str, text: str | int) -> ET.Element:
    child = ET.SubElement(parent, f"{{{NS}}}{tag}")
    child.text = str(text)
    return child


def write_mppx_from_markdown(markdown: str) -> bytes:
    tasks = _tasks_from_markdown(markdown)
    project = ET.Element(f"{{{NS}}}Project", {"xmlns": NS})
    _sub(project, "Name", "fusion-office project")
    _sub(project, "StartDate", str(date.today()))
    tasks_el = ET.SubElement(project, f"{{{NS}}}Tasks")
    for index, task in enumerate(tasks, start=1):
        task_el = ET.SubElement(tasks_el, f"{{{NS}}}Task")
        _sub(task_el, "UID", index)
        _sub(task_el, "ID", index)
        _sub(task_el, "Name", str(task["name"]))
        if task["start"]:
            _sub(task_el, "Start", str(task["start"]))
        days = int(task["days"])  # type: ignore[arg-type]
        _sub(task_el, "Duration", f"PT{days * 8}H0M0S")
        if days == 0:
            _sub(task_el, "Milestone", "1")
        for dep in task["deps"]:  # type: ignore[union-attr]
            link = ET.SubElement(task_el, f"{{{NS}}}PredecessorLink")
            _sub(link, "PredecessorUID", dep)
    ET.indent(project)
    written = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(project, encoding="UTF-8")
    logger.info("wrote mppx from markdown: %d tasks, %d bytes", len(tasks), len(written))
    return written
