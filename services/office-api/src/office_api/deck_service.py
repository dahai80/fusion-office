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
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode

from .artifact_blobs import ArtifactAccessError, ArtifactIntegrityError, signed_artifact_query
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
        self._locks_guard = threading.Lock()
        self._artifact_locations: dict[str, str] = {}
        self._artifact_index_complete = False
        self._artifact_index_building = False
        self._artifact_index_condition = threading.Condition(self._locks_guard)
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
        with self._locks_guard:
            lock = self._locks.get(deck_id)
            if lock is None:
                lock = threading.RLock()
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

    def _read_deck_state(self, deck_id: str) -> dict:
        state_path = self._deck_dir(deck_id, create=False) / "state.json"
        if not state_path.is_file():
            raise DeckNotFoundError(f"deck {deck_id} not found")
        return json.loads(state_path.read_text(encoding="utf-8"))

    def _ensure_artifact_index(self) -> None:
        with self._artifact_index_condition:
            while not self._artifact_index_complete and self._artifact_index_building:
                self._artifact_index_condition.wait()
            if self._artifact_index_complete:
                return
            self._artifact_index_building = True
        try:
            locations: dict[str, str] = {}
            for deck_dir in self.workspace.glob("dk_*"):
                if not re.fullmatch(r"dk_[a-f0-9]{10}", deck_dir.name):
                    continue
                deck_id = deck_dir.name
                try:
                    with self._lock_for(deck_id):
                        state = self._read_deck_state(deck_id)
                except (OSError, ValueError, DeckNotFoundError):
                    log.warning("artifact index skipped invalid deck state %s", deck_id)
                    continue
                for artifact_id in state.get("artifacts", {}):
                    if re.fullmatch(r"[a-f0-9]{32}", artifact_id):
                        locations[artifact_id] = deck_id
            with self._artifact_index_condition:
                self._artifact_locations.update(locations)
                self._artifact_index_complete = True
                log.info("artifact index snapshot ready with %d descriptors", len(self._artifact_locations))
        finally:
            with self._artifact_index_condition:
                self._artifact_index_building = False
                self._artifact_index_condition.notify_all()

    def _index_artifact(self, artifact_id: str, deck_id: str) -> None:
        with self._artifact_index_condition:
            self._artifact_locations[artifact_id] = deck_id

    @contextmanager
    def _find_artifact(self, artifact_id: str, tenant_id: str) -> Iterator[tuple[dict, dict]]:
        if not re.fullmatch(r"[a-f0-9]{32}", artifact_id):
            raise DeckNotFoundError("artifact not found")
        self._ensure_artifact_index()
        with self._artifact_index_condition:
            deck_id = self._artifact_locations.get(artifact_id)
        if deck_id is None:
            raise DeckNotFoundError("artifact not found")
        with self._lock_for(deck_id):
            try:
                state = self._read_deck_state(deck_id)
            except (OSError, ValueError) as error:
                log.error("artifact state unreadable artifact_id=%s deck_id=%s", artifact_id, deck_id)
                raise ArtifactIntegrityError("artifact state unreadable") from error
            descriptor = state.get("artifacts", {}).get(artifact_id)
            if descriptor is None:
                with self._artifact_index_condition:
                    self._artifact_locations.pop(artifact_id, None)
                raise DeckNotFoundError("artifact not found")
            if descriptor.get("tenant_id") != tenant_id:
                log.warning("artifact access denied artifact_id=%s caller_tenant=%s reason=tenant_mismatch ts=%d", artifact_id, tenant_id, int(time.time()))
                raise ArtifactAccessError("artifact tenant mismatch", "E_ARTIFACT_TENANT_MISMATCH")
            if descriptor.get("deck_id") != deck_id or descriptor.get("revision") is None or descriptor.get("kind") not in {"pptx", "png"}:
                log.error("artifact descriptor invalid artifact_id=%s deck_id=%s", artifact_id, deck_id)
                raise ArtifactIntegrityError("artifact descriptor binding mismatch")
            yield state, descriptor

    def _artifact_descriptor(self, deck_id: str, revision: int, kind: str, relative_path: str, tenant_id: str, owner_id: str, digest: str, size_bytes: int, dpi: int | None = None, page_index: int | None = None) -> dict:
        descriptor = {
            "artifact_id": uuid.uuid4().hex,
            "deck_id": deck_id,
            "revision": revision,
            "kind": kind,
            "tenant_id": tenant_id,
            "owner_id": owner_id,
            "path": relative_path,
            "sha256": digest,
            "size_bytes": size_bytes,
            "mime": "application/vnd.openxmlformats-officedocument.presentationml.presentation" if kind == "pptx" else "image/png",
        }
        if dpi is not None:
            descriptor["dpi"] = dpi
        if page_index is not None:
            descriptor["page_index"] = page_index
        return descriptor

    def register_artifact(self, deck_id: str, revision: int, kind: str, path: Path, tenant_id: str, owner_id: str, dpi: int | None = None, page_index: int | None = None) -> dict:
        if kind not in {"pptx", "png"}:
            raise ValueError(f"unsupported artifact kind {kind!r}")
        source = Path(path)
        deck_dir = self._deck_dir(deck_id, create=False)
        try:
            relative = source.resolve().relative_to(deck_dir.resolve())
        except ValueError as error:
            raise ArtifactIntegrityError("artifact path escapes deck workspace") from error
        if source.is_symlink() or not source.is_file():
            raise DeckNotFoundError("artifact source file not found")
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        relative_path = f"{deck_id}/{relative.as_posix()}"
        with self._lock_for(deck_id):
            state = self._load_state(deck_id)
            for existing in state.get("artifacts", {}).values():
                if (
                    existing.get("path") == relative_path
                    and existing.get("kind") == kind
                    and existing.get("revision") == revision
                    and existing.get("tenant_id") == tenant_id
                    and existing.get("owner_id") == owner_id
                    and existing.get("sha256") == digest
                    and existing.get("size_bytes") == len(data)
                    and existing.get("dpi") == dpi
                    and existing.get("page_index") == page_index
                ):
                    log.info("reused artifact %s deck=%s revision=%d kind=%s bytes=%d", existing["artifact_id"], deck_id, revision, kind, len(data))
                    return existing
            descriptor = self._artifact_descriptor(deck_id, revision, kind, relative_path, tenant_id, owner_id, digest, len(data), dpi, page_index)
            state.setdefault("artifacts", {})[descriptor["artifact_id"]] = descriptor
            self._save_state(deck_id, state)
            self._index_artifact(descriptor["artifact_id"], deck_id)
        log.info("registered artifact %s deck=%s revision=%d kind=%s bytes=%d", descriptor["artifact_id"], deck_id, revision, kind, len(data))
        return descriptor

    def artifact_response_fields(self, descriptor: dict, tenant_id: str) -> dict:
        if descriptor.get("tenant_id") != tenant_id:
            raise ArtifactAccessError("artifact tenant mismatch")
        artifact_id = descriptor["artifact_id"]
        query = signed_artifact_query(artifact_id, tenant_id)
        kind = descriptor["kind"]
        return {
            f"{kind}_artifact_id": artifact_id,
            f"{kind}_url": f"/v1/artifacts/{artifact_id}?{urlencode(query)}",
            "sha256": descriptor["sha256"],
            "size_bytes": descriptor["size_bytes"],
        }

    def read_blob(self, artifact_id: str, tenant_id: str, caller: CallerContext | None = None) -> tuple[dict, bytes]:
        with self._find_artifact(artifact_id, tenant_id) as (state, descriptor):
            deck_id = descriptor["deck_id"]
            if caller is not None:
                if caller.tenant_id != tenant_id:
                    log.warning("artifact caller tenant mismatch artifact_id=%s caller_tenant=%s signed_tenant=%s ts=%d", artifact_id, caller.tenant_id, tenant_id, int(time.time()))
                    raise ArtifactAccessError("artifact caller tenant mismatch", "E_ARTIFACT_TENANT_MISMATCH")
                self._authorize(deck_id, state, caller, "read_blob")
            elif not state.get("tenant_id") or not state.get("owner_id"):
                self._deny(deck_id, CallerContext(tenant_id, "signed-url"), "read_blob", "quarantined")
            deck_dir = self._deck_dir(deck_id, create=False).resolve()
            path = self.workspace / descriptor["path"]
            try:
                path.resolve().relative_to(deck_dir)
            except ValueError as error:
                log.error("artifact path escaped deck artifact_id=%s deck_id=%s", artifact_id, deck_id)
                raise ArtifactIntegrityError("artifact path escapes deck workspace") from error
            if path.is_symlink() or not path.is_file():
                raise DeckNotFoundError("artifact blob not found")
            data = path.read_bytes()
            if not hashlib.sha256(data).hexdigest() == descriptor["sha256"] or len(data) != descriptor["size_bytes"]:
                log.error("artifact storage digest mismatch artifact_id=%s deck_id=%s", artifact_id, deck_id)
                raise ArtifactIntegrityError("artifact storage digest mismatch")
            return descriptor, data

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
            "artifacts": {},
        }
        self._save_state(deck_id, state)
        descriptor = self.register_artifact(deck_id, revision, "pptx", artifact_path, caller.tenant_id, caller.owner_id)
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
                **self.artifact_response_fields(descriptor, caller.tenant_id),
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
        relative_path = f"{deck_id}/{artifact_path.name}"
        descriptor = self._artifact_descriptor(
            deck_id, revision, "pptx", relative_path, state["tenant_id"], state["owner_id"],
            hashlib.sha256(rendered).hexdigest(), len(rendered),
        )
        state.setdefault("artifacts", {})[descriptor["artifact_id"]] = descriptor
        self._save_state(deck_id, state)
        self._index_artifact(descriptor["artifact_id"], deck_id)
        self._prune_revisions(deck_id, state)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        log.info("patched deck %s: revision %d, %d ops, %d diagnostics, %d ms", deck_id, revision, len(operations), len(diagnostics), elapsed_ms)
        return {
            "deck_id": deck_id,
            "previous_revision": expected_revision,
            "new_revision": revision,
            "artifact": {
                "pptx_uri": f"/v1/decks/{deck_id}/artifact",
                **self.artifact_response_fields(descriptor, state["tenant_id"]),
            },
            "affected_slide_ids": touched,
            "diagnostics": diagnostics,
            "previews": [],
            "compile_and_render_ms": elapsed_ms,
        }

    def _prune_revisions(self, deck_id: str, state: dict | None = None) -> None:
        artifacts = sorted(
            self._deck_dir(deck_id).glob(f"{deck_id}_r*.pptx"),
            key=lambda path: int(path.stem.rsplit("_r", 1)[1]),
        )
        pruned: set[Path] = set()
        for old in artifacts[:-RETAINED_REVISIONS]:
            old.unlink(missing_ok=True)
            pruned.add(old.resolve())
            log.info("pruned old revision artifact %s", old.name)
        if not pruned:
            return
        state = state if state is not None else self._load_state(deck_id)
        retained = {
            artifact_id: descriptor
            for artifact_id, descriptor in state.get("artifacts", {}).items()
            if (self.workspace / descriptor["path"]).resolve() not in pruned
        }
        if len(retained) != len(state.get("artifacts", {})):
            removed = set(state.get("artifacts", {})) - set(retained)
            state["artifacts"] = retained
            with self._artifact_index_condition:
                for artifact_id in removed:
                    self._artifact_locations.pop(artifact_id, None)
            self._save_state(deck_id, state)

    def read_artifact(self, deck_id: str, revision: int | None = None, caller: CallerContext | None = None) -> bytes:
        if caller is None:
            raise DeckAccessError("caller identity required", "E_CALLER_IDENTITY_REQUIRED")
        state = self._load_state_for(deck_id, caller, "read_artifact")
        rev = revision if revision is not None else state["revision"]
        path = self._deck_dir(deck_id, create=False) / f"{deck_id}_r{rev}.pptx"
        if not path.is_file():
            raise DeckNotFoundError(f"artifact for deck {deck_id} revision {rev} not found")
        return path.read_bytes()


