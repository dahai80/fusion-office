# Bundled reference masters (templates/ at the repo root). The smart-office
# export flow on fusion-mlx.cn (and any other fusion-* consumer) fetches a
# master here, then posts it back to /v1/pptx/build per the issue #95
# contract — the template part stays required, so no endpoint signature
# changes. Master files are produced by the fusion-office-templates
# generators from the single token source templates/fusion-tokens.json.

from __future__ import annotations

import hashlib
from pathlib import Path

from fusion_core.config import get_env

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Allowlist — names are matched exactly, so a request path can never escape
# the templates directory.
MASTER_FILES: dict[str, dict[str, str]] = {
    "Fusion-Master-PPTX.pptx": {"kind": "pptx", "mime": PPTX_MIME},
    "Fusion-Master-DOCX.docx": {"kind": "docx", "mime": DOCX_MIME},
    "Fusion-Master-XLSX.xlsx": {"kind": "xlsx", "mime": XLSX_MIME},
    "Fusion-Master-PDF.pdf": {"kind": "pdf", "mime": "application/pdf"},
    "fusion-tokens.json": {"kind": "tokens", "mime": "application/json"},
}


def template_dir() -> Path:
    configured = get_env("FUSION_OFFICE_TEMPLATES_DIR", "")
    if configured:
        return Path(configured)
    # Package layout: <repo>/services/office-api/src/office_api/ -> repo root
    # is four parents up, masters live in <repo>/templates/.
    return Path(__file__).resolve().parents[4] / "templates"


def list_templates() -> list[dict[str, object]]:
    root = template_dir()
    items: list[dict[str, object]] = []
    for name, meta in MASTER_FILES.items():
        path = root / name
        if not path.is_file():
            continue
        data = path.read_bytes()
        items.append(
            {
                "name": name,
                "kind": meta["kind"],
                "mime": meta["mime"],
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    return items


def read_template(name: str) -> tuple[bytes, dict[str, str]] | None:
    meta = MASTER_FILES.get(name)
    if meta is None:
        return None
    path = template_dir() / name
    if not path.is_file():
        return None
    return path.read_bytes(), meta


def extract_tokens(name: str) -> dict | None:
    """Derive ThemeTokens-equivalent dict from a bundled master's token source.
    Issue #135: brain-compiled decks (DeckAST) need the Fusion master's brand
    colors as a ThemeTokens override. The canonical source is fusion-tokens.json
    (the same file the generators consume). Returns a dict matching the
    ThemeTokens schema fields (bg, surface, text_primary, accent, ...).
    """
    meta = MASTER_FILES.get(name)
    if meta is None or meta["kind"] != "tokens":
        # Only the tokens file yields tokens directly; pptx/docx masters
        # share the same token source, so map them to it.
        if meta is None:
            return None
        tokens_name = "fusion-tokens.json"
        tokens_path = template_dir() / tokens_name
        if not tokens_path.is_file():
            return None
    else:
        tokens_path = template_dir() / name
        if not tokens_path.is_file():
            return None
    import json
    raw = json.loads(tokens_path.read_text(encoding="utf-8"))
    c = raw.get("color", {})
    # Map fusion-tokens color roles -> ThemeTokens fields.
    # bg: white (light) or surfaceDark (dark); the Fusion default is light.
    bg = c.get("white", "#FFFFFF").lstrip("#")
    return {
        "bg": bg,
        "surface": c.get("surface", "#F5F5F7").lstrip("#"),
        "surface_alt": c.get("surface", "#F5F5F7").lstrip("#"),
        "border": c.get("border", "#D2D2D7").lstrip("#"),
        "text_primary": c.get("ink", "#0F172A").lstrip("#"),
        "text_secondary": c.get("slate", "#475569").lstrip("#"),
        "text_muted": c.get("slateLight", "#94A3B8").lstrip("#"),
        "accent": c.get("primary", "#0071E3").lstrip("#"),
        "accent_soft": c.get("primaryLight", "#4DA3FF").lstrip("#"),
        "positive": c.get("green", "#2EA44F").lstrip("#"),
        "positive_bg": "ECFDF5",
        "negative": c.get("red", "#E5484D").lstrip("#"),
        "negative_bg": "FEF2F2",
        "warn": c.get("orange", "#F97316").lstrip("#"),
        "warn_bg": "FFFBEB",
        "code_bg": c.get("surface", "#F5F5F7").lstrip("#"),
    }
