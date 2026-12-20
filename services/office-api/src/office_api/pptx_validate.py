# Issue #145: OOXML compliance gate for emitted .pptx files — zip
# structure lint (duplicate entries, dangling relationships, content-type
# coverage, path traversal) plus optional ECMA-376 XSD validation when the
# schema bundle is present on the host.
from __future__ import annotations

import logging
import os
import posixpath
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

log = logging.getLogger("office_api.pptx_validate")

XSD_DIR_ENV = "FUSION_OFFICE_ECMA376_XSD_DIR"

_PRESENTATIONML_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
_DRAWINGML_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_CHART_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_TYPES_NS = "{http://schemas.openxmlformats.org/package/2006/content-types}"

# Root element namespace -> XSD file name inside the ECMA-376 bundle.
_ROOT_NS_TO_XSD = {
    _PRESENTATIONML_NS: "pml.xsd",
    _DRAWINGML_NS: "dml-main.xsd",
    _CHART_NS: "dml-chart.xsd",
}

_schema_cache: dict[tuple[str, str], object] = {}


def xsd_dir() -> Path | None:
    raw = os.environ.get(XSD_DIR_ENV, "")
    if raw and Path(raw).is_dir():
        return Path(raw)
    return None


def _etree():
    try:
        from lxml import etree
    except ImportError as error:
        raise RuntimeError(
            f"XSD leg needs lxml installed or {XSD_DIR_ENV} unset (zip lint still runs)"
        ) from error
    return etree


def _load_schema(xsd_dir_path: Path, xsd_name: str):
    etree = _etree()

    key = (str(xsd_dir_path), xsd_name)
    cached = _schema_cache.get(key)
    if cached is not None:
        return cached
    schema_doc = etree.parse(str(xsd_dir_path / xsd_name))
    schema = etree.XMLSchema(schema_doc)
    _schema_cache[key] = schema
    return schema


def validate_part_xml(root_ns: str, xml_bytes: bytes, xsd_dir_path: Path) -> str | None:
    xsd_name = _ROOT_NS_TO_XSD.get(root_ns)
    if xsd_name is None or not (xsd_dir_path / xsd_name).is_file():
        return None
    etree = _etree()

    schema = _load_schema(xsd_dir_path, xsd_name)
    try:
        doc = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError as error:
        return f"XML syntax error: {error}"
    if not schema.validate(doc):
        first = schema.error_log.filter_from_errors()[0] if schema.error_log else None
        detail = f"{first.line}:{first.message}" if first is not None else "invalid"
        return f"XSD validation failed against {xsd_name}: {detail}"
    return None


def lint_zip(path: Path) -> list[str]:
    # Zip structure leg (issue #145): duplicate entries (the ghost-region
    # trap), dangling relationships, parts missing from [Content_Types].xml,
    # and absolute/escaping entry names.
    errors: list[str] = []
    try:
        zf = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as error:
        return [f"unreadable zip: {error}"]
    with zf:
        names = [info.filename for info in zf.infolist()]
        seen: set[str] = set()
        for name in names:
            if name in seen:
                errors.append(f"duplicate zip entry: {name}")
            seen.add(name)
            if name.startswith("/") or ".." in name.split("/") or "\\" in name:
                errors.append(f"unsafe zip entry name: {name}")
        if not names:
            return ["empty zip"]
        parts = {
            n
            for n in names
            if not n.endswith("/") and not n.endswith(".rels") and n != "[Content_Types].xml"
        }
        rels_parts = {n for n in names if n.endswith(".rels")}
        try:
            types_root = ET.fromstring(zf.read("[Content_Types].xml"))
        except ET.ParseError as error:
            return errors + [f"[Content_Types].xml unparsable: {error}"]
        defaults = {
            e.get("Extension", "").lower() for e in types_root.findall(f"{_TYPES_NS}Default")
        }
        overrides = {e.get("PartName", "") for e in types_root.findall(f"{_TYPES_NS}Override")}
        for part in sorted(parts):
            if f"/{part}" in overrides:
                continue
            ext = part.rsplit(".", 1)[-1].lower() if "." in part else ""
            if ext not in defaults:
                errors.append(f"part missing from [Content_Types].xml: {part}")
        for rels_name in sorted(rels_parts):
            base_dir = posixpath.dirname(posixpath.dirname(rels_name))
            try:
                rels_root = ET.fromstring(zf.read(rels_name))
            except ET.ParseError as error:
                errors.append(f"{rels_name} unparsable: {error}")
                continue
            for rel in rels_root.findall(f"{_REL_NS}Relationship"):
                target = rel.get("Target", "")
                mode = rel.get("TargetMode", "Internal")
                if mode == "External":
                    continue
                resolved = posixpath.normpath(posixpath.join(base_dir, target)) if target else ""
                if resolved.lstrip("/") not in seen:
                    errors.append(f"dangling relationship in {rels_name}: {target}")
    return errors


def validate_pptx(path: Path, *, with_xsd: bool | None = None) -> dict:
    # Full gate: zip lint always; XSD leg only when the ECMA-376 bundle is
    # available (CI installs it, local runs skip with a loud log).
    errors = lint_zip(path)
    xsd_dir_path = xsd_dir()
    xsd_checked = 0
    xsd_skipped = xsd_dir_path is None
    if xsd_dir_path is not None and with_xsd is not False:
        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                if not name.endswith(".xml") or name == "[Content_Types].xml":
                    continue
                if "/media/" in name or name.endswith((".png", ".jpg", ".jpeg", ".gif")):
                    continue
                try:
                    root = ET.fromstring(zf.read(name))
                except ET.ParseError:
                    continue
                root_ns = root.tag.split("}")[0].lstrip("{") if root.tag.startswith("{") else ""
                if root_ns not in _ROOT_NS_TO_XSD:
                    continue
                xsd_checked += 1
                error = validate_part_xml(root_ns, zf.read(name), xsd_dir_path)
                if error:
                    errors.append(f"{name}: {error}")
    elif with_xsd is True and xsd_dir_path is None:
        errors.append(f"XSD leg requested but {XSD_DIR_ENV} is not set or missing")
    if xsd_skipped:
        log.warning("ECMA-376 XSD leg skipped: %s not set; zip lint still ran", XSD_DIR_ENV)
    result = {
        "ok": not errors,
        "errors": errors,
        "xsd_parts_checked": xsd_checked,
        "xsd_skipped": xsd_skipped,
    }
    if errors:
        log.error("pptx compliance failed for %s: %s", path.name, errors[:3])
    return result
