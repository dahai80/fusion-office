# Deck compiler service (spec sections two and four): deck store on disk,
# compile orchestration, revision-locked patching, and manifest reads.
# Deterministic only — the LLM conversation lives upstream in cowork.
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import uuid
from pathlib import Path

from .deck_ast import DeckAST, DeckNotFoundError, RevisionMismatchError, SlideNotFoundError
from .deck_lint import lint_deck
from .deck_render import PythonPptxBackend
from .identity import CallerContext, DeckAccessError

log = logging.getLogger("office_api.deck_service")

RETAINED_REVISIONS = 5


def _content_hash(slide) -> str:
    payload = json.dumps(slide.model_dump(), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _manifest_of(ast: DeckAST) -> list[dict]:
    return [
        {
            "page_index": page,
            "slide_id": s.slide_id,
            "layout": s.layout,
            "content_hash": _content_hash(s),
        }
        for page, s in enumerate(ast.slides, start=1)
    ]


class DeckCompilerService:
    def __init__(self, workspace_dir: Path) -> None:
        self.workspace = Path(workspace_dir)
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.workspace.chmod(0o700)
        if (self.workspace.stat().st_mode & 0o077) != 0:
            raise PermissionError(f"deck workspace {self.workspace} has unsafe permissions")
        self._locks: dict[str, threading.Lock] = {}
        log.info("deck workspace ready at %s (mode 0700)", self.workspace)

    def _deck_dir(self, deck_id: str, create: bool = True) -> Path:
        if not re.fullmatch(r"dk_[a-f0-9]{10}", deck_id):
            raise DeckNotFoundError(f"deck {deck_id!r} not found")
        d = self.workspace / deck_id
        if create:
            d.mkdir(parents=True, exist_ok=True)
            d.chmod(0o700)
        return d

    def _lock_for(self, deck_id: str) -> threading.Lock:
        lock = self._locks.get(deck_id)
        if lock is None:
            lock = threading.Lock()
            self._locks[deck_id] = lock
        return lock

    def _load_state(self, deck_id: str) -> dict:
        state_path = self._deck_dir(deck_id, create=False) / "state.json"
        if not state_path.is_file():
            raise DeckNotFoundError(f"deck {deck_id} not found")
        return json.loads(state_path.read_text(encoding="utf-8"))

    def _save_state(self, deck_id: str, state: dict) -> None:
        state_path = self._deck_dir(deck_id) / "state.json"
        state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        state_path.chmod(0o600)

    def _authorize(self, deck_id: str, state: dict, caller: CallerContext, operation: str) -> None:
        if not state.get("tenant_id") or not state.get("owner_id"):
            self._deny(deck_id, caller, operation, "quarantined")
        allowed = caller.is_admin or (
            caller.tenant_id == state["tenant_id"]
            and (caller.owner_id == state["owner_id"] or caller.owner_id in state.get("acl", []))
        )
        if not allowed:
            self._deny(deck_id, caller, operation, "forbidden")

    def _deny(self, deck_id: str, caller: CallerContext, operation: str, reason: str) -> None:
        code = "E_DECK_QUARANTINED" if reason == "quarantined" else "E_DECK_FORBIDDEN"
        log.warning(
            "deck access denied caller_tenant=%s caller_owner=%s deck_id=%s operation=%s ts=%d reason=%s",
            caller.tenant_id, caller.owner_id, deck_id, operation, int(time.time()), reason,
        )
        raise DeckAccessError(f"deck access denied: {reason}", code)

    def _load_state_for(self, deck_id: str, caller: CallerContext, operation: str) -> dict:
        state = self._load_state(deck_id)
        self._authorize(deck_id, state, caller, operation)
        return state

    def compile_deck(self, payload: dict, strict_mode: bool = False, auto_shrink: bool = True, min_font_pt: float = 11.0, caller: CallerContext | None = None) -> dict:
        if caller is None:
            raise DeckAccessError("caller identity required", "E_CALLER_IDENTITY_REQUIRED")
        started = time.perf_counter()
        try:
            ast = DeckAST.model_validate(payload)
        except Exception as error:
            log.warning("deck compile rejected: %s", str(error)[:300])
            raise ValueError(f"E_SCHEMA_INVALID: {str(error)[:600]}") from error
        lint_diags = lint_deck(ast)
        backend = PythonPptxBackend()
        rendered, render_diags = backend.build_pptx(ast, auto_shrink=auto_shrink, min_font_pt=min_font_pt)
        diagnostics = lint_diags + [d for d in render_diags if d["severity"] == "error"]
        errors = [d for d in diagnostics if d["severity"] == "error"]
        if errors and strict_mode:
            raise ValueError(f"E_COMPILE_STRICT: {len(errors)} error diagnostics; fix and retry")
        deck_id = f"dk_{uuid.uuid4().hex[:10]}"
        revision = 1
        artifact_name = f"{deck_id}_r{revision}.pptx"
        artifact_path = self._deck_dir(deck_id) / artifact_name
        artifact_path.write_bytes(rendered)
        artifact_path.chmod(0o600)
        manifest = _manifest_of(ast)
        slide_stats = [
            {"slide_id": m["slide_id"], "min_rendered_font_pt": s.min_rendered_font_pt, "overlap_pairs": s.overlap_pairs}
            for m, s in zip(manifest, backend.last_slide_stats)
        ]
        state = {
            "deck_id": deck_id,
            "tenant_id": caller.tenant_id,
            "owner_id": caller.owner_id,
            "created_at": int(time.time()),
            "acl": [],
            "meta": ast.meta.model_dump(),
            "theme": ast.theme.model_dump(),
            "ast": payload,
            "revision": revision,
            "slide_stats": slide_stats,
            "updated_at": time.time(),
        }
        self._save_state(deck_id, state)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        status = "compiled" if not errors else ("compiled_with_warnings" if not errors else "compiled_with_errors")
        if not errors and any(d["severity"] == "warning" for d in diagnostics):
            status = "compiled_with_warnings"
        layouts = [m["layout"] for m in manifest]
        diversity = len(set(layouts)) / len(layouts) if layouts else 0.0
        log.info("compiled deck %s: %d slides, status=%s, %d diagnostics", deck_id, len(manifest), status, len(diagnostics))
        return {
            "deck_id": deck_id,
            "revision": revision,
            "status": status,
            "artifact": {
                "pptx_uri": f"/v1/decks/{deck_id}/artifact",
                "size_bytes": len(rendered),
                "sha256": hashlib.sha256(rendered).hexdigest(),
            },
            "slide_manifest": manifest,
            "diagnostics": diagnostics,
            "metrics": {
                "slide_count": len(manifest),
                "layout_diversity_ratio": round(diversity, 2),
                "error_count": len(errors),
                "warning_count": len(diagnostics) - len(errors),
                "compile_ms": elapsed_ms,
            },
        }

    def get_manifest(self, deck_id: str, caller: CallerContext) -> dict:
        state = self._load_state_for(deck_id, caller, "get_manifest")
        ast = DeckAST.model_validate(state["ast"])
        manifest = _manifest_of(ast)
        log.info("manifest deck %s: revision %d, %d slides", deck_id, state["revision"], len(manifest))
        return {"deck_id": deck_id, "latest_revision": state["revision"], "slides": manifest, "meta": state["meta"]}

    def _apply_ops(self, slides: list, operations: list[dict]) -> list:
        slides = list(slides)
        touched: list[str] = []
        for op in operations:
            kind = op.get("op")
            if kind == "replace_slide":
                idx = self._index_of(slides, op["slide_id"])
                slides[idx] = op["slide"]
                touched.append(op["slide_id"])
            elif kind == "delete_slide":
                idx = self._index_of(slides, op["slide_id"])
                slides.pop(idx)
                touched.append(op["slide_id"])
            elif kind == "insert_after":
                idx = self._index_of(slides, op["target_slide_id"])
                slides.insert(idx + 1, op["slide"])
                touched.append(op["slide"]["slide_id"])
            elif kind == "reorder_slides":
                ids = op.get("slide_ids")
                if not isinstance(ids, list) or not ids:
                    raise ValueError("reorder_slides requires slide_ids")
                current = [s.get("slide_id") for s in slides]
                if sorted(ids) != sorted(current) or len(ids) != len(current):
                    raise ValueError("reorder_slides slide_ids must match all existing slide ids exactly")
                by_id = {s.get("slide_id"): s for s in slides}
                slides = [by_id[i] for i in ids]
                touched = list(ids)
            else:
                raise ValueError(f"unknown patch op {kind!r}")
        return slides, touched

    @staticmethod
    def _index_of(slides: list, slide_id: str) -> int:
        for i, s in enumerate(slides):
            if s.get("slide_id") == slide_id:
                return i
        raise SlideNotFoundError(f"slide {slide_id} not found")

    def patch_slide(self, deck_id: str, expected_revision: int, operations: list[dict], caller: CallerContext) -> dict:
        with self._lock_for(deck_id):
            return self._patch_slide_locked(deck_id, expected_revision, operations, caller)

    def _patch_slide_locked(self, deck_id: str, expected_revision: int, operations: list[dict], caller: CallerContext) -> dict:
        started = time.perf_counter()
        state = self._load_state_for(deck_id, caller, "patch_slide")
        if expected_revision != state["revision"]:
            ast = DeckAST.model_validate(state["ast"])
            raise RevisionMismatchError(state["revision"], _manifest_of(ast))
        new_slides, touched = self._apply_ops(state["ast"]["slides"], operations)
        new_payload = dict(state["ast"])
        new_payload["slides"] = new_slides
        ast = DeckAST.model_validate(new_payload)
        lint_diags = lint_deck(ast)
        backend = PythonPptxBackend()
        rendered, render_diags = backend.build_pptx(ast)
        diagnostics = lint_diags + [d for d in render_diags if d["severity"] == "error"]
        revision = state["revision"] + 1
        artifact_path = self._deck_dir(deck_id) / f"{deck_id}_r{revision}.pptx"
        artifact_path.write_bytes(rendered)
        artifact_path.chmod(0o600)
        state["ast"] = new_payload
        state["revision"] = revision
        manifest = _manifest_of(ast)
        state["slide_stats"] = [
            {"slide_id": m["slide_id"], "min_rendered_font_pt": s.min_rendered_font_pt, "overlap_pairs": s.overlap_pairs}
            for m, s in zip(manifest, backend.last_slide_stats)
        ]
        state["updated_at"] = time.time()
        self._save_state(deck_id, state)
        self._prune_revisions(deck_id)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        log.info("patched deck %s: revision %d, %d ops, %d diagnostics, %d ms", deck_id, revision, len(operations), len(diagnostics), elapsed_ms)
        return {
            "deck_id": deck_id,
            "previous_revision": expected_revision,
            "new_revision": revision,
            "artifact": {"pptx_uri": f"/v1/decks/{deck_id}/artifact", "sha256": hashlib.sha256(rendered).hexdigest()},
            "affected_slide_ids": touched,
            "diagnostics": diagnostics,
            "previews": [],
            "compile_and_render_ms": elapsed_ms,
        }

    def _prune_revisions(self, deck_id: str) -> None:
        artifacts = sorted(self._deck_dir(deck_id).glob(f"{deck_id}_r*.pptx"))
        for old in artifacts[:-RETAINED_REVISIONS]:
            old.unlink(missing_ok=True)
            log.info("pruned old revision artifact %s", old.name)

    def read_artifact(self, deck_id: str, revision: int | None = None, caller: CallerContext | None = None) -> bytes:
        if caller is None:
            raise DeckAccessError("caller identity required", "E_CALLER_IDENTITY_REQUIRED")
        state = self._load_state_for(deck_id, caller, "read_artifact")
        rev = revision if revision is not None else state["revision"]
        path = self._deck_dir(deck_id, create=False) / f"{deck_id}_r{rev}.pptx"
        if not path.is_file():
            raise DeckNotFoundError(f"artifact for deck {deck_id} revision {rev} not found")
        return path.read_bytes()


