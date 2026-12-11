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
