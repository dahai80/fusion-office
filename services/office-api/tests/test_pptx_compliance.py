# Issue #145: OOXML compliance gate — zip lint leg, ECMA-376 XSD leg
# (skipped loudly when the schema bundle is absent), golden 20 decks across
# simple/complex/master-template/patched classes, and the LibreOffice
# round-trip leg when soffice is on the host.
from __future__ import annotations

import io
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from office_api import pptx_validate
from office_api.deck_preview import soffice_binary
from office_api.deck_service import DeckCompilerService
from office_api.identity import CallerContext
from office_api.master_templates import read_template
from office_api.pptx import build_deck
from office_api.pptx_validate import lint_zip, validate_pptx

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "golden_decks"
GOLDEN = sorted(FIXTURES.glob("golden_*.json"))
CALLER = CallerContext("tenant-a", "user-a")


@pytest.fixture()
def svc(tmp_path):
    return DeckCompilerService(workspace_dir=tmp_path)


@pytest.fixture(autouse=True)
def identity_key(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", "test-secret-32-byte-minimum-value")


def _zip_bytes(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _rels(entries: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + entries + "</Relationships>"
    ).encode()


def _types_xml() -> bytes:
    return (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        b'<Default Extension="rels" ContentType="a"/>'
        b'<Default Extension="xml" ContentType="b"/>'
        b"</Types>"
    )


def test_lint_catches_duplicate_entries(tmp_path) -> None:
    path = tmp_path / "dup.pptx"
    buf = io.BytesIO(_zip_bytes({"[Content_Types].xml": _types_xml(), "ppt/a.xml": b"<x/>"}))
    with zipfile.ZipFile(buf, "a") as zf:
        zf.writestr("ppt/a.xml", b"<x/>")
    path.write_bytes(buf.getvalue())
    errors = lint_zip(path)
    assert any("duplicate zip entry" in e for e in errors)


def test_lint_catches_dangling_relationship(tmp_path) -> None:
    path = tmp_path / "dangling.pptx"
    path.write_bytes(_zip_bytes({
        "[Content_Types].xml": _types_xml(),
        "ppt/a.xml": b"<x/>",
        "ppt/_rels/a.xml.rels": _rels('<Relationship Id="r1" Target="slides/missing.xml"/>'),
    }))
    errors = lint_zip(path)
    assert any("dangling relationship" in e for e in errors)


def test_lint_catches_missing_content_type(tmp_path) -> None:
    path = tmp_path / "types.pptx"
    path.write_bytes(_zip_bytes({
        "[Content_Types].xml": _types_xml(),
        "ppt/media/pic.bin": b"xx",
    }))
    errors = lint_zip(path)
    assert any("missing from [Content_Types].xml" in e for e in errors)


def test_lint_catches_unsafe_entry_name(tmp_path) -> None:
    path = tmp_path / "escape.pptx"
    path.write_bytes(_zip_bytes({
        "[Content_Types].xml": _types_xml(),
        "../escape.xml": b"<x/>",
    }))
    errors = lint_zip(path)
    assert any("unsafe zip entry" in e for e in errors)


def _flatten_body_strings(body: dict, limit: int = 6) -> list[str]:
    out: list[str] = []

    def walk(value) -> None:
        if len(out) >= limit:
            return
        if isinstance(value, str):
            out.append(value)
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(body)
    return out[:limit]


def _plan_to_build_slides(plan: dict) -> list[dict]:
    # Master-template class: the AST slide plan rides through build_deck's
    # op surface (layout names fall back to the template default when the
    # master has no matching layout — the WARNING path issue #95 defines).
    slides = []
    for s in plan["slides"]:
        op = {"layout": s["layout"], "title": s["title"], "body": _flatten_body_strings(s["body"])}
        if s.get("takeaway"):
            op["notes"] = s["takeaway"]
        slides.append(op)
    return slides


def test_real_compiled_deck_passes_lint(svc, tmp_path) -> None:
    deck = json.loads((FIXTURES / "golden_06_complex_1.json").read_text())
    resp = svc.compile_deck(deck, caller=CALLER)
    path = tmp_path / "compiled.pptx"
    path.write_bytes(svc.read_artifact(resp["deck_id"], 1, CALLER))
    result = validate_pptx(path)
    assert result["ok"], result["errors"]


def test_master_template_build_passes_lint(tmp_path) -> None:
    bundled = read_template("Fusion-Master-PPTX.pptx")
    if bundled is None:
        pytest.skip("bundled Fusion-Master-PPTX.pptx unavailable")
    plan = json.loads((FIXTURES / "golden_11_master_1.json").read_text())
    written = build_deck(bundled[0], _plan_to_build_slides(plan))
    path = tmp_path / "master.pptx"
    path.write_bytes(written)
    result = validate_pptx(path)
    assert result["ok"], result["errors"]


def test_xsd_leg_runs_when_bundle_present(svc, tmp_path) -> None:
    if pptx_validate.xsd_dir() is None:
        pytest.skip(f"{pptx_validate.XSD_DIR_ENV} not set; XSD leg runs in CI")
    deck = json.loads((FIXTURES / "golden_01_simple_1.json").read_text())
    resp = svc.compile_deck(deck, caller=CALLER)
    path = tmp_path / "compiled.pptx"
    path.write_bytes(svc.read_artifact(resp["deck_id"], 1, CALLER))
    result = validate_pptx(path, with_xsd=True)
    assert result["ok"], result["errors"]
    assert result["xsd_parts_checked"] > 0


def _roundtrip_with_soffice(path: Path) -> None:
    # LibreOffice round-trip leg (issue #145): opens, re-saves, and the
    # result re-validates. Skipped loudly when soffice is absent (the CI
    # runner installs LibreOffice; PowerPoint/Keynote/WPS stay on the
    # manual gate in docs/pptx-compliance-manual-gate.md).
    binary = soffice_binary()
    if binary is None:
        pytest.skip("no soffice on host; LibreOffice round-trip runs in CI")
    out_dir = path.parent / f"rt-{path.stem}"
    out_dir.mkdir()
    subprocess.run(
        [binary, "--headless", "--norestore", "--nolockcheck", "--nofirststartwizard",
         f"-env:UserInstallation=file://{out_dir}/profile",
         "--convert-to", "pptx", "--outdir", str(out_dir), str(path)],
        check=True, timeout=120, capture_output=True,
    )
    roundtripped = out_dir / path.name
    assert roundtripped.is_file(), f"LibreOffice produced no pptx for {path.name}"
    # Zip lint + reopen only: LibreOffice's own writer emits transitional
    # percent facets its own way, so the XSD leg stays scoped to the decks
    # office-api emits, not to the renderer's re-save.
    result = validate_pptx(roundtripped, with_xsd=False)
    assert result["ok"], result["errors"]
    from pptx import Presentation

    Presentation(str(roundtripped))


@pytest.mark.parametrize("fixture_path", GOLDEN, ids=[p.stem for p in GOLDEN])
def test_golden_deck_compliance(svc, tmp_path, fixture_path: Path) -> None:
    assert len(GOLDEN) == 20
    payload = json.loads(fixture_path.read_text())
    plan = payload["ast"] if "patch_ops" in payload else payload
    deck_class = fixture_path.stem.split("_")[2]
    if deck_class == "master":
        bundled = read_template("Fusion-Master-PPTX.pptx")
        if bundled is None:
            pytest.skip("bundled Fusion-Master-PPTX.pptx unavailable")
        data = build_deck(bundled[0], _plan_to_build_slides(plan))
    else:
        resp = svc.compile_deck(plan, caller=CALLER)
        deck_id = resp["deck_id"]
        data = svc.read_artifact(deck_id, 1, CALLER)
        for op in payload.get("patch_ops", []):
            state = svc.load_state(deck_id)
            resp = svc.patch_slide(deck_id, state["revision"], [op], CALLER)
            data = svc.read_artifact(deck_id, resp["new_revision"], CALLER)
    path = tmp_path / f"{fixture_path.stem}.pptx"
    path.write_bytes(data)
    result = validate_pptx(path)
    assert result["ok"], result["errors"]
    _roundtrip_with_soffice(path)
