from __future__ import annotations

import json
import logging

from fusion_contracts import CONTRACTS_DIR

log = logging.getLogger(__name__)


def read_contract(name: str) -> bytes | None:
    manifest = json.loads((CONTRACTS_DIR / "manifest.json").read_text(encoding="utf-8"))
    if name not in manifest:
        return None
    try:
        return (CONTRACTS_DIR / f"{name}.json").read_bytes()
    except OSError:
        log.exception("canonical contract %s could not be read", name)
        raise
