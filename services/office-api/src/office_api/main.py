# HTTP surface for the fusion-office capability service. Contract:
# https://github.com/dahai80/fusion-office/issues/1. Business logic stays in
# the consuming application.

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import time
import urllib.parse
import uuid
import zipfile
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import uvicorn
from docx.opc.exceptions import PackageNotFoundError
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fusion_core.config import get_env, service_port
from openpyxl.utils.exceptions import InvalidFileException
from pptx.exc import PackageNotFoundError as PptxPackageNotFoundError

from . import __version__
from .artifact import (
    artifact_block,
    docx_preview_text,
    envelope,
    pptx_preview_text,
    wants_envelope,
    xlsx_preview_text,
)
from .artifact_blobs import ArtifactAccessError, ArtifactIntegrityError, verify_artifact_token, verify_signed_query
from .deck_ast import (
    DIAGNOSTIC_CODES,
    LAYOUT_BUDGETS,
    DeckAST,
    DeckNotFoundError,
    RevisionMismatchError,
    SlideNotFoundError,
)
from .deck_preview import ALLOWED_DPI, RenderPoolUnavailableError, render_pages
from .deck_render import FULL_BLEED_LAYOUTS
from .deck_service import DeckCompilerService
from .deck_store import retained_revisions
from .deck_telemetry import compute_visual_telemetry
from .deck_tokens import THEME_REGISTRY, hex_to_rgb
from .docx import fill_document, parse_document
from .extract import UnsupportedFormat, detect_format, extract_text
from .graph import derive_graph
from .identity import DeckAccessError, IdentityConfigurationError, authenticate
from .ingest import iter_sections, office_format, parse_office_markdown, validate_office
from .markdown import parse_blocks, write_docx_from_markdown
from .master_templates import MASTER_FILES, list_templates, read_template
from .mppx_write import write_mppx_from_markdown
from .outcomes import append_record, default_sink, grep_sink, validate_record
from .pdf_write import write_pdf_from_markdown
from .pptx import build_deck, inspect_layouts, parse_deck, write_deck, write_deck_from_markdown
from .rewards import score_rules
from .wire_contracts import read_contract
from .xlsx import parse_workbook, sketch_workbook, write_workbook_from_markdown

logging.basicConfig(
    level=get_env("FUSION_OFFICE_API_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("office_api")

MAX_BYTES = get_env("FUSION_OFFICE_API_MAX_BYTES", 100 * 1024 * 1024, cast=int)
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

# Deck compiler store (intelligent-office spec): deck state + revision
# artifacts live outside the code tree; the path is deploy-configurable.
DECKS_DIR = Path(
    get_env("FUSION_OFFICE_API_DECKS_DIR", str(Path(__file__).resolve().parents[4] / "data" / "decks"))
)
deck_service = DeckCompilerService(workspace_dir=DECKS_DIR)

from .mcp_binding import build_mcp_server

_mcp_server = build_mcp_server(deck_service)
_mcp_app = _mcp_server.http_app(path="/", transport="streamable-http")


@asynccontextmanager
async def _lifespan(app: FastAPI):
    warn_unstamped_deploy()
    async with _mcp_app.lifespan(_mcp_app):
        yield


app = FastAPI(title="fusion-office", version=__version__, lifespan=_lifespan)
app.mount("/mcp", _mcp_app)
log.info("MCP deck tools mounted at /mcp")



def warn_unstamped_deploy() -> None:
    # Deploy identity contract (docs/deploy.md): a service that comes up
    # without a DEPLOY_ID stamp counts as an incomplete deploy — the
    # 2026-12-14 incident hid exactly this way. Fail visible, not silent.
    if _deploy_id() == "dev":
        log.warning(
            "deploy_id is 'dev': no FUSION_OFFICE_DEPLOY_ID env and no DEPLOY_ID stamp file "
            "— this deploy counts as INCOMPLETE; stamp the deployed SHA per docs/deploy.md"
        )

# The outcome endpoint (#33) is called from the browser apps, which run on
# other loopback ports (5189-5191 in dev, 11485-11489 in the shell). Loopback
# origins only; the service itself still binds to 127.0.0.1.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def _content_disposition(filename: str) -> str:
    # Response headers are latin-1-encoded by the ASGI layer; a non-latin-1
    # filename (e.g. CJK) must ride in the RFC 5987 `filename*` parameter
    # with an ASCII fallback, or the response 500s after the work is done.
    try:
        filename.encode("latin-1")
    except UnicodeEncodeError:
        ext = filename.rpartition(".")[2]
        fallback = f"deck.{ext}" if ext and ext.isascii() else "deck.pptx"
        quoted = urllib.parse.quote(filename, safe="")
        log.info("content-disposition: filename %r not latin-1, using RFC 5987", filename)
        return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quoted}"
    return f'attachment; filename="{filename}"'


async def _read_limited(upload: UploadFile) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_BYTES:
            log.warning("upload %s exceeded %d bytes", upload.filename, MAX_BYTES)
            raise HTTPException(status_code=413, detail="file too large")
        chunks.append(chunk)
    return b"".join(chunks)


def _invalid(kind: str, error: Exception) -> HTTPException:
    log.warning("invalid %s upload: %s", kind, error)
    return HTTPException(status_code=422, detail=f"invalid {kind}: {error}")


@app.get("/v1/graph")
def graph() -> dict[str, object]:
    # Issue #50 (CrossEnv): deterministic entity-tool graph over the endpoint
    # registry — cross-app task synthesis consumes this, not an LLM.
    return derive_graph()


@app.get("/healthz")
@app.get("/health")
def healthz() -> dict[str, str]:
    # Issue #150: /health keeps the loopback-plane convention (mlx/identity/
    # cowork answer /health); /healthz stays for existing probes.
    return {"status": "ok", "version": __version__, "deploy_id": _deploy_id()}


# ---------------------------------------------------------------------------
# Deck compiler (/v1/decks/*) — the deterministic document-engine contract
# from architecture/intelligent-office-20260-1214.md section two. Upstream
# agents (cowork / agent-studio) call these; the site GUI stays untouched.
# ---------------------------------------------------------------------------

@app.exception_handler(DeckAccessError)
async def _handle_deck_access(_: Request, exc: DeckAccessError) -> JSONResponse:
    status = 401 if exc.code.startswith("E_CALLER_IDENTITY") else 403
    log.info("deck request rejected status=%d code=%s", status, exc.code)
    return JSONResponse(status_code=status, content={"code": exc.code, "message": str(exc)})


@app.exception_handler(ArtifactAccessError)
async def _handle_artifact_access(_: Request, exc: ArtifactAccessError) -> JSONResponse:
    tenant_mismatch = exc.code == "E_ARTIFACT_TENANT_MISMATCH"
    status = 403 if tenant_mismatch else 401
    code = "E_ARTIFACT_AUTH" if tenant_mismatch else exc.code
    log.info("artifact request rejected status=%d code=%s", status, exc.code)
    return JSONResponse(status_code=status, content={"code": code, "message": str(exc)})


@app.exception_handler(ArtifactIntegrityError)
async def _handle_artifact_integrity(_: Request, exc: ArtifactIntegrityError) -> JSONResponse:
    log.error("artifact integrity failure: %s", exc)
    return JSONResponse(status_code=409, content={"code": "E_ARTIFACT_INTEGRITY", "message": str(exc)})


@app.exception_handler(IdentityConfigurationError)
async def _handle_identity_configuration(_: Request, exc: IdentityConfigurationError) -> JSONResponse:
    log.error("deck identity configuration invalid: %s", exc)
    return JSONResponse(status_code=503, content={"code": "E_IDENTITY_CONFIGURATION", "message": str(exc)})


@app.exception_handler(RevisionMismatchError)
async def _handle_revision_mismatch(_: Request, exc: RevisionMismatchError) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "code": "E_REVISION_MISMATCH",
            "message": str(exc),
            "latest_revision": exc.latest_revision,
            "slide_manifest": exc.slide_manifest,
        },
    )


@app.exception_handler(DeckNotFoundError)
async def _handle_deck_not_found(_: Request, exc: DeckNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"code": "E_DECK_NOT_FOUND", "message": str(exc)})


@app.exception_handler(SlideNotFoundError)
async def _handle_slide_not_found(_: Request, exc: SlideNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"code": "E_SLIDE_ID_NOT_FOUND", "message": str(exc)})


@app.exception_handler(RenderPoolUnavailableError)
async def _handle_render_unavailable(_: Request, exc: RenderPoolUnavailableError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"code": "E_RENDER_POOL_UNAVAILABLE", "message": str(exc)})


@app.get("/v1/contracts/{name}")
def canonical_contract(name: str) -> Response:
    data = read_contract(name)
    if data is None:
        raise HTTPException(status_code=404, detail=f"unknown contract {name!r}")
    return Response(content=data, media_type="application/json")


@app.get("/v1/decks/schema")
def deck_schema() -> dict[str, object]:
    # Compiler self-description: agents read budgets here before generating
    # an AST, which is what keeps oversized copy out of the pipeline.
    return {
        "schema_version": "1.0",
        "themes": ["exec_light", "tech_dark", "academic_clean"],
        "layout_budgets": LAYOUT_BUDGETS,
        "json_schema": DeckAST.model_json_schema(),
        "diagnostic_codes": DIAGNOSTIC_CODES,
        "patch_operations": ["replace_slide", "delete_slide", "insert_after", "insert_before", "move_slide"],
        "retained_revisions": retained_revisions(),
    }


@app.post("/v1/decks/compile")
async def deck_compile(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception as error:
        raise HTTPException(status_code=422, detail=f"body is not JSON: {error}") from error
    ast = body.get("ast") if isinstance(body, dict) else None
    if ast is None:
        raise HTTPException(status_code=422, detail="body must be {ast, options}")
    options = body.get("options") or {}
    if not isinstance(options, dict):
        raise HTTPException(status_code=422, detail="options must be an object")
    try:
        result = deck_service.compile_deck(
            ast,
            strict_mode=bool(options.get("strict_mode", False)),
            auto_shrink=bool(options.get("auto_shrink_font", True)),
            min_font_pt=float(options.get("min_font_pt", 11.0)),
            caller=authenticate(request.headers),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return JSONResponse(result)


@app.get("/v1/decks/{deck_id}/manifest")
def deck_manifest(deck_id: str, request: Request) -> JSONResponse:
    return JSONResponse(deck_service.get_manifest(deck_id, authenticate(request.headers)))


@app.patch("/v1/decks/{deck_id}/slides")
async def deck_patch(deck_id: str, request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception as error:
        raise HTTPException(status_code=422, detail=f"body is not JSON: {error}") from error
    expected = body.get("expected_revision")
    operations = body.get("operations")
    if not isinstance(expected, int) or not isinstance(operations, list):
        raise HTTPException(status_code=422, detail="body must be {expected_revision, operations}")
    try:
        result = deck_service.patch_slide(deck_id, expected, operations, authenticate(request.headers))
    except (ValueError, KeyError) as error:
        raise HTTPException(status_code=422, detail=f"invalid patch op: {error}") from error
    return JSONResponse(result)


@app.post("/v1/decks/{deck_id}/preview")
async def deck_preview_route(deck_id: str, request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception as error:
        raise HTTPException(status_code=422, detail=f"body is not JSON: {error}") from error
    state = deck_service._load_state_for(deck_id, authenticate(request.headers), "render_preview")
    revision = body.get("revision") or state["revision"]
    if revision != state["revision"]:
        raise HTTPException(status_code=409, detail=f"revision {revision} stale; latest {state['revision']}")
    slide_ids = body.get("slide_ids") or []
    dpi = int(body.get("dpi", 150))
    if dpi not in ALLOWED_DPI:
        raise HTTPException(status_code=422, detail=f"dpi must be one of {sorted(ALLOWED_DPI)}")
    manifest = deck_service.get_manifest(deck_id, authenticate(request.headers))
    missing = set(slide_ids) - {m["slide_id"] for m in manifest["slides"]}
    if missing:
        raise SlideNotFoundError(f"slide ids not in deck: {sorted(missing)}")
    requested = [m for m in manifest["slides"] if not slide_ids or m["slide_id"] in slide_ids]
    theme_id = state["theme"]["theme_id"]
    bg_rgb = hex_to_rgb(THEME_REGISTRY[theme_id].bg)
    out_dir = Path(deck_service._deck_dir(deck_id)) / "previews" / f"r{revision}" / f"dpi{dpi}"
    artifact_path = Path(deck_service._deck_dir(deck_id)) / f"{deck_id}_r{revision}.pptx"
    if not artifact_path.is_file():
        # Blob-storage migration: compiled pptx lives in the content-addressed
        # blob store; materialize it for the local renderer on demand.
        data = deck_service.read_artifact(deck_id, revision, authenticate(request.headers))
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_path.write_bytes(data)
    stats_by_id = {s["slide_id"]: s for s in state.get("slide_stats", [])}
    started = time.perf_counter()
    pngs_exist = {}
    for m in requested:
        png = out_dir / f"p{m['page_index']:02d}.png"
        pngs_exist[m["slide_id"]] = png.is_file()
    cache_hits = sum(1 for v in pngs_exist.values() if v)
    need_render = not all(pngs_exist.values())
    if need_render:
        pngs = await render_pages(artifact_path, out_dir, dpi)
        for i, src in enumerate(pngs, start=1):
            src.rename(out_dir / f"p{i:02d}.png")
    out_dir.chmod(0o700)
    for png in out_dir.glob("p*.png"):
        png.chmod(0o600)
    render_ms = int((time.perf_counter() - started) * 1000)
    job_id = uuid.uuid4().hex[:12]
    renders = []
    for m in requested:
        png = out_dir / f"p{m['page_index']:02d}.png"
        with png.open("rb") as fh:
            tel = compute_visual_telemetry(
                fh.read(), bg_rgb,
                full_bleed=m["layout"] in FULL_BLEED_LAYOUTS,
                overlap_pairs=stats_by_id.get(m["slide_id"], {}).get("overlap_pairs", 0),
                min_font=stats_by_id.get(m["slide_id"], {}).get("min_rendered_font_pt", 12.0),
            )
        renders.append({
            "page_index": m["page_index"],
            "slide_id": m["slide_id"],
            "content_hash": m["content_hash"],
            **deck_service.artifact_response_fields(
                deck_service.register_artifact(
                    deck_id, revision, "png", png,
                    state["tenant_id"], state["owner_id"], dpi=dpi, page_index=m["page_index"],
                ),
                state["tenant_id"],
            ),
            "image_uri": f"/v1/decks/{deck_id}/preview/r{revision}/dpi{dpi}/p{m['page_index']:02d}.png" if png.is_file() else None,
            "visual_telemetry": tel,
        })
    render_ms = int((time.perf_counter() - started) * 1000)
    log.info("preview deck %s r%d: %d pages, %d ms, cache_hits %d", deck_id, revision, len(renders), render_ms, cache_hits)
    return JSONResponse(
        {
            "deck_id": deck_id, "revision": revision, "cache_hits": cache_hits,
            "render_ms": render_ms, "width_px": int(12.8 * dpi),
            "renders": renders,
        },
        headers={"X-Job-Id": job_id},
    )


@app.get("/v1/decks/{deck_id}/preview/r{revision}/dpi{dpi}/p{page_index}.png")
def deck_preview_blob(deck_id: str, revision: int, dpi: int, page_index: int, request: Request) -> Response:
    state = deck_service._load_state_for(deck_id, authenticate(request.headers), "read_preview")
    for descriptor in state.get("artifacts", {}).values():
        if descriptor.get("kind") == "png" and descriptor.get("revision") == revision and descriptor.get("dpi") == dpi and descriptor.get("page_index") == page_index:
            resolved, data = deck_service.read_blob(descriptor["artifact_id"], state["tenant_id"], authenticate(request.headers))
            return Response(content=data, media_type=resolved["mime"], headers={
                "Content-SHA256": hashlib.sha256(data).hexdigest(),
                "X-Artifact-Deck-Id": deck_id,
                "X-Artifact-Revision": str(revision),
                "Cache-Control": "private, no-store",
            })
    raise DeckNotFoundError("preview artifact not found")


@app.get("/v1/artifacts/{artifact_id}")
def artifact_blob(artifact_id: str, request: Request) -> Response:
    tenant_id = request.query_params.get("tenant_id", "")
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        if not tenant_id:
            try:
                encoded = token.split(".", 1)[0]
                claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
                tenant_id = claims["tenant_id"]
                if not isinstance(tenant_id, str):
                    raise ValueError("tenant claim type")
            except (ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError) as error:
                raise ArtifactAccessError("invalid artifact token") from error
        verify_artifact_token(token, artifact_id, tenant_id)
    else:
        raw_expires = request.query_params.get("expires", "")
        try:
            expires = int(raw_expires)
        except (TypeError, ValueError) as error:
            raise ArtifactAccessError("invalid artifact expiry") from error
        verify_signed_query(artifact_id, tenant_id, expires, request.query_params.get("signature", ""))
    caller = authenticate(request.headers) if "X-Fusion-Caller" in request.headers or "x-fusion-caller" in request.headers else None
    descriptor, data = deck_service.read_blob(artifact_id, tenant_id, caller)
    return Response(content=data, media_type=descriptor["mime"], headers={
        "Content-SHA256": hashlib.sha256(data).hexdigest(),
        "X-Artifact-Deck-Id": descriptor["deck_id"],
        "X-Artifact-Revision": str(descriptor["revision"]),
        "Cache-Control": "private, no-store",
    })


@app.get("/v1/decks/{deck_id}/artifact")
def deck_artifact(deck_id: str, request: Request, revision: Annotated[int | None, Query()] = None) -> Response:
    caller = authenticate(request.headers)
    data = deck_service.read_artifact(deck_id, revision, caller)
    filename = f"{deck_id}_r{revision}.pptx" if revision else f"{deck_id}.pptx"
    # Friendly filename (user feedback 2027-01-01): the AST meta.title names
    # the download; path-unsafe characters are stripped and the deck id stays
    # as the fallback when the title is empty.
    title = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", deck_service.deck_title(deck_id, caller)).strip()[:48].strip()
    if title:
        filename = f"{title}_r{revision}.pptx" if revision else f"{title}.pptx"
    headers = {
        "X-Office-Doc-SHA256": hashlib.sha256(data).hexdigest(),
        "Content-Disposition": _content_disposition(filename),
    }
    return Response(content=data, media_type=PPTX_MIME, headers=headers)


def _deploy_id() -> str:
    # Wheel installs move this file below .venv, so locate the checkout root
    # from either layout instead of relying on a fixed number of parents.
    env = get_env("FUSION_OFFICE_DEPLOY_ID", "")
    if env:
        return env.strip()[:64]
    explicit = get_env("FUSION_OFFICE_DEPLOY_ID_FILE", "")
    source = Path(__file__).resolve()
    candidates = [Path(explicit)] if explicit else []
    if ".venv" in source.parts:
        candidates.append(
            source.parents[len(source.parts) - source.parts.index(".venv") - 1] / "DEPLOY_ID"
        )
    else:
        candidates.append(source.parents[4] / "DEPLOY_ID")
    for stamp in candidates:
        if stamp.is_file():
            return stamp.read_text(encoding="utf-8").strip()[:64] or "unknown"
    log.debug("no deploy identity stamp found; candidates=%s", candidates)
    return "dev"


@app.get("/readyz")
def readyz() -> dict[str, str]:
    return {"status": "ready"}


@app.post("/v1/xlsx/parse")
async def xlsx_parse(
    file: Annotated[UploadFile, File()],
    mode: Annotated[str, Form()] = "full",
    sheet: Annotated[str, Form()] = "",
    region: Annotated[str, Form()] = "",
    artifact_mode: Annotated[str, Form()] = "",
) -> JSONResponse:
    content = await _read_limited(file)
    if not content:
        raise HTTPException(status_code=422, detail="empty file")
    try:
        # Issue #45, region-wise pattern: mode=sketch answers structure only
        # (dimensions, block ranges, headers); mode=full with sheet+region
        # reads one localized region, capped, with absolute range names.
        if mode == "sketch":
            parsed = sketch_workbook(content)
        else:
            parsed = parse_workbook(content, sheet=sheet or None, region=region or None)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError) as error:
        raise _invalid("xlsx", error) from error
    if wants_envelope(artifact_mode):
        # Issue #53: describe the source document for the artifact index.
        parsed["artifact"] = artifact_block(
            "xlsx", file.filename or "workbook.xlsx", content, xlsx_preview_text(parsed)
        )
    log.info("parsed xlsx %s (mode=%s): %d sheets", file.filename, mode, len(parsed["sheets"]))
    return JSONResponse(parsed)


@app.get("/v1/rollouts/grep")
def rollouts_grep(
    q: Annotated[str, Query(min_length=1)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict[str, object]:
    # Issue #45 (GrepMem pattern): regex retrieval over the append-only
    # outcome sink — exact facts across sessions, no new storage.
    try:
        re.compile(q)
    except re.error as error:
        raise HTTPException(status_code=422, detail=f"invalid regex: {error}") from error
    sink = default_sink()
    if not sink.exists():
        return {"matches": [], "pattern": q, "truncated": False, "sink": str(sink), "exists": False}
    result = grep_sink(sink, q, limit=limit)
    result["sink"] = str(sink)
    result["exists"] = True
    return result


@app.post("/v1/docx/fill")
async def docx_fill(
    file: Annotated[UploadFile, File()],
    values: Annotated[str, Form()],
    artifact_mode: Annotated[str, Form()] = "",
) -> Response:
    try:
        replacements = json.loads(values)
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=422, detail=f"values is not JSON: {error}") from error
    if not isinstance(replacements, dict):
        raise HTTPException(status_code=422, detail="values must be a JSON object")
    content = await _read_limited(file)
    if not content:
        raise HTTPException(status_code=422, detail="empty file")
    try:
        filled, unfilled = fill_document(content, replacements)
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as error:
        raise _invalid("docx", error) from error
    if wants_envelope(artifact_mode):
        # Issue #53: the artifact index consumes the envelope, not the bytes.
        preview = docx_preview_text(parse_document(filled))
        log.info(
            "filled docx %s: %d bytes, unfilled=%s (envelope)",
            file.filename,
            len(filled),
            ",".join(unfilled) or "-",
        )
        return JSONResponse(envelope("docx", file.filename or "filled.docx", filled, preview))
    headers: dict[str, str] = {
        "X-Office-Doc-SHA256": hashlib.sha256(filled).hexdigest(),
        "Content-Disposition": 'attachment; filename="filled.docx"',
    }
    if unfilled:
        headers["X-Office-Unfilled"] = ",".join(unfilled)
    log.info(
        "filled docx %s: %d bytes, unfilled=%s",
        file.filename,
        len(filled),
        ",".join(unfilled) or "-",
    )
    return Response(content=filled, media_type=DOCX_MIME, headers=headers)


@app.post("/v1/docx/parse")
async def docx_parse(
    file: Annotated[UploadFile, File()],
    artifact_mode: Annotated[str, Form()] = "",
) -> JSONResponse:
    content = await _read_limited(file)
    if not content:
        raise HTTPException(status_code=422, detail="empty file")
    try:
        parsed = parse_document(content)
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as error:
        raise _invalid("docx", error) from error
    if wants_envelope(artifact_mode):
        parsed["artifact"] = artifact_block(
            "docx", file.filename or "document.docx", content, docx_preview_text(parsed)
        )
    log.info("parsed docx %s: %d blocks", file.filename, len(parsed["blocks"]))
    return JSONResponse(parsed)


async def _mirror_headers(
    request: Request, fmt: str, markdown: str, filename: str
) -> dict[str, str]:
    # W3 write-through: push the markdown source into artifacts-engine and
    # expose the artifact id on the response. Best-effort; failure logs only.
    from .mirror import mirror_write

    tenant = request.headers.get("X-Tenant-Id", "")
    caller = request.headers.get("X-Caller-User-Id", "")
    doc_sha = hashlib.sha256(markdown.encode("utf-8")).hexdigest()
    artifact_id = await mirror_write(markdown, fmt, doc_sha, filename, tenant, caller)
    if artifact_id:
        return {"X-Office-Artifact-Id": artifact_id}
    return {}


@app.post("/v1/docx/write")
async def docx_write(
    request: Request,
    markdown: Annotated[str, Form()],
    artifact_mode: Annotated[str, Form()] = "",
) -> Response:
    try:
        written = write_docx_from_markdown(markdown)
    except (KeyError, ValueError) as error:
        raise _invalid("docx", error) from error
    if wants_envelope(artifact_mode):
        # Issue #53: the artifact index consumes the envelope, not the bytes.
        preview = docx_preview_text(parse_document(written))
        log.info("wrote docx from markdown: %d bytes (envelope)", len(written))
        return JSONResponse(envelope("docx", "document.docx", written, preview))
    headers: dict[str, str] = {
        "X-Office-Doc-SHA256": hashlib.sha256(written).hexdigest(),
        "Content-Disposition": 'attachment; filename="document.docx"',
    }
    headers.update(await _mirror_headers(request, "docx", markdown, "document.docx"))
    log.info("wrote docx from markdown: %d bytes", len(written))
    return Response(content=written, media_type=DOCX_MIME, headers=headers)


@app.post("/v1/xlsx/write")
async def xlsx_write(
    request: Request,
    markdown: Annotated[str, Form()],
    artifact_mode: Annotated[str, Form()] = "",
) -> Response:
    # W2 (#32): markdown -> xlsx write-back so fusion-doc drops its export
    # degradation branch. Symmetric with /v1/docx/write and /v1/pptx/write.
    try:
        written = write_workbook_from_markdown(markdown)
    except (KeyError, ValueError) as error:
        raise _invalid("xlsx", error) from error
    if wants_envelope(artifact_mode):
        preview = xlsx_preview_text(parse_workbook(written))
        log.info("wrote xlsx from markdown: %d bytes (envelope)", len(written))
        return JSONResponse(envelope("xlsx", "workbook.xlsx", written, preview))
    headers: dict[str, str] = {
        "X-Office-Doc-SHA256": hashlib.sha256(written).hexdigest(),
        "Content-Disposition": 'attachment; filename="workbook.xlsx"',
    }
    headers.update(await _mirror_headers(request, "xlsx", markdown, "workbook.xlsx"))
    log.info("wrote xlsx from markdown: %d bytes", len(written))
    return Response(
        content=written,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )


# PDF + MS-Project write-back (issue #103): sibling formats of the markdown
# write family. PDF renders through reportlab (CJK on the built-in
# STSong-Light CID font); MSPDI is the open MS-Project XML interchange —
# `.mpp` itself is a closed binary format and honestly out of reach.
@app.post("/v1/pdf/write")
async def pdf_write(
    request: Request,
    markdown: Annotated[str, Form()],
    artifact_mode: Annotated[str, Form()] = "",
) -> Response:
    try:
        written = write_pdf_from_markdown(markdown)
    except (KeyError, ValueError) as error:
        raise _invalid("pdf", error) from error
    if wants_envelope(artifact_mode):
        preview = markdown[:500]
        log.info("wrote pdf from markdown: %d bytes (envelope)", len(written))
        return JSONResponse(envelope("pdf", "document.pdf", written, preview))
    headers: dict[str, str] = {
        "X-Office-Doc-SHA256": hashlib.sha256(written).hexdigest(),
        "Content-Disposition": 'attachment; filename="document.pdf"',
    }
    headers.update(await _mirror_headers(request, "pdf", markdown, "document.pdf"))
    return Response(content=written, media_type="application/pdf", headers=headers)


@app.post("/v1/mppx/write")
async def mppx_write(
    request: Request,
    markdown: Annotated[str, Form()],
    artifact_mode: Annotated[str, Form()] = "",
) -> Response:
    try:
        written = write_mppx_from_markdown(markdown)
    except (KeyError, ValueError) as error:
        raise _invalid("mppx", error) from error
    if wants_envelope(artifact_mode):
        preview = markdown[:500]
        log.info("wrote mppx from markdown: %d bytes (envelope)", len(written))
        return JSONResponse(envelope("mppx", "project.xml", written, preview))
    headers: dict[str, str] = {
        "X-Office-Doc-SHA256": hashlib.sha256(written).hexdigest(),
        "Content-Disposition": 'attachment; filename="project.xml"',
    }
    headers.update(await _mirror_headers(request, "mppx", markdown, "project.xml"))
    return Response(content=written, media_type="application/xml", headers=headers)


# Ingest limits (consolidation plan 4.6): inputs above STREAM_FORCE_BYTES must
# use stream=true; anything above HARD_CAP_BYTES is rejected outright.
STREAM_FORCE_BYTES = get_env("FUSION_OFFICE_API_INGEST_STREAM_FORCE", 50 * 1024 * 1024, cast=int)
INGEST_HARD_CAP_BYTES = get_env(
    "FUSION_OFFICE_API_INGEST_HARD_CAP", 2 * 1024 * 1024 * 1024, cast=int
)


@app.post("/v1/ingest/extract-sections")
async def ingest_extract_sections(
    file: Annotated[UploadFile, File()],
    stream: Annotated[bool, Form()] = False,
) -> Response:
    filename = file.filename or ""
    try:
        fmt = office_format(filename)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(4 * 1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > INGEST_HARD_CAP_BYTES:
            log.warning("ingest %s rejected: %d bytes over hard cap", filename, total)
            raise HTTPException(status_code=413, detail="file over 2GB hard cap")
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise HTTPException(status_code=422, detail="empty file")
    if total > STREAM_FORCE_BYTES and not stream:
        log.info("ingest %s: %d bytes requires stream mode", filename, total)
        raise HTTPException(
            status_code=413,
            detail="file over 50MB: retry with stream=true",
        )
    try:
        validate_office(content, fmt)
        markdown = parse_office_markdown(content, fmt)
    except (
        PackageNotFoundError,
        PptxPackageNotFoundError,
        zipfile.BadZipFile,
        ValueError,
    ) as error:
        raise _invalid(fmt, error) from error
    doc_sha = hashlib.sha256(content).hexdigest()
    if not stream:
        sections = list(iter_sections(markdown))
        log.info("ingest %s (%s): %d sections", filename, fmt, len(sections))
        # markdown travels with the sync body so the artifacts-engine shadow
        # mode can compare parse-level output byte-for-byte.
        return JSONResponse({"sections": sections, "markdown": markdown, "doc_sha256": doc_sha})

    def ndjson() -> Iterator[bytes]:
        count = 0
        for section in iter_sections(markdown):
            count += 1
            yield (json.dumps(section, ensure_ascii=False) + "\n").encode("utf-8")
        summary = {"done": True, "section_count": count, "doc_sha256": doc_sha}
        yield (json.dumps(summary, ensure_ascii=False) + "\n").encode("utf-8")
        log.info("ingest stream %s (%s): %d sections", filename, fmt, count)

    return StreamingResponse(ndjson(), media_type="application/x-ndjson")


@app.post("/v1/pptx/parse")
async def pptx_parse(
    file: Annotated[UploadFile, File()],
    artifact_mode: Annotated[str, Form()] = "",
) -> JSONResponse:
    content = await _read_limited(file)
    if not content:
        raise HTTPException(status_code=422, detail="empty file")
    try:
        parsed = parse_deck(content)
    except (
        PackageNotFoundError,
        PptxPackageNotFoundError,
        zipfile.BadZipFile,
        KeyError,
        ValueError,
    ) as error:
        raise _invalid("pptx", error) from error
    if wants_envelope(artifact_mode):
        parsed["artifact"] = artifact_block(
            "pptx", file.filename or "deck.pptx", content, pptx_preview_text(parsed)
        )
    log.info("parsed pptx %s: %d slides", file.filename, len(parsed["slides"]))
    return JSONResponse(parsed)


@app.post("/v1/pptx/write")
async def pptx_write(
    request: Request,
    file: Annotated[UploadFile | None, File()] = None,
    slides: Annotated[str, Form()] = "",
    format: Annotated[str, Form()] = "ops",
    artifact_mode: Annotated[str, Form()] = "",
) -> Response:
    if format == "markdown":
        # Markdown mode regenerates a fresh deck (#36); the file part is not read.
        try:
            written = write_deck_from_markdown(slides)
        except (KeyError, ValueError) as error:
            raise _invalid("pptx", error) from error
        slide_count = sum(1 for block in parse_blocks(slides) if block["kind"] == "heading")
    elif format == "ops":
        try:
            ops = json.loads(slides)
        except json.JSONDecodeError as error:
            raise HTTPException(status_code=422, detail=f"slides is not JSON: {error}") from error
        if not isinstance(ops, list) or any(not isinstance(op, dict) for op in ops):
            raise HTTPException(status_code=422, detail="slides must be a JSON array of objects")
        content = b""
        if file is not None and file.filename:
            content = await _read_limited(file)
        try:
            written = write_deck(content or None, ops)
        except (
            PackageNotFoundError,
            PptxPackageNotFoundError,
            zipfile.BadZipFile,
            KeyError,
            ValueError,
        ) as error:
            raise _invalid("pptx", error) from error
        slide_count = len(ops)
    else:
        raise HTTPException(status_code=422, detail="format must be 'ops' or 'markdown'")
    if wants_envelope(artifact_mode):
        # Issue #53: the artifact index consumes the envelope, not the bytes.
        preview = pptx_preview_text(parse_deck(written))
        log.info("wrote pptx: %d bytes, %d slides (envelope)", len(written), slide_count)
        return JSONResponse(envelope("pptx", "deck.pptx", written, preview))
    headers: dict[str, str] = {
        "X-Office-Doc-SHA256": hashlib.sha256(written).hexdigest(),
        "Content-Disposition": 'attachment; filename="deck.pptx"',
        "X-Office-Slide-Count": str(slide_count),
    }
    if format == "markdown":
        # Ops mode has no markdown source to mirror; only markdown-mode writes
        # carry a source of truth worth persisting to artifacts-engine.
        headers.update(await _mirror_headers(request, "pptx", slides, "deck.pptx"))
    return Response(content=written, media_type=PPTX_MIME, headers=headers)


# Template-based deck build (issue #95): the consumer uploads its official
# master and a slide plan; the response is the assembled binary. When no
# template is uploaded the bundled Fusion-Master-PPTX is used as the default
# style source (16:9, Fusion tokens) — a build without any master at all
# remains /v1/pptx/write's job, and a missing bundled master fails loud 404.
@app.post("/v1/pptx/layouts")
async def pptx_layouts(template: Annotated[UploadFile, File()] = None) -> JSONResponse:
    # Layout inventory of an uploaded master: real layout names plus title /
    # content placeholder structure, so callers can address slides without
    # guessing English names a localized master never matches.
    if template is None or not template.filename:
        bundled = read_template("Fusion-Master-PPTX.pptx")
        if bundled is None:
            raise HTTPException(
                status_code=404,
                detail="no template uploaded and the bundled Fusion-Master-PPTX.pptx is unavailable; set FUSION_OFFICE_TEMPLATES_DIR to the templates directory",
            )
        content, _meta = bundled
    else:
        content = await _read_limited(template)
    try:
        inventory = inspect_layouts(content)
    except (PackageNotFoundError, PptxPackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as error:
        raise _invalid("pptx", error) from error
    log.info("pptx/layouts: %d layouts inventoried", inventory["layout_count"])
    return JSONResponse(inventory)


@app.post("/v1/pptx/build")
async def pptx_build(
    template: Annotated[UploadFile, File()] = None,
    slides: Annotated[str, Form()] = "[]",
    keep_template_slides: Annotated[str, Form()] = "",
    artifact_mode: Annotated[str, Form()] = "",
) -> Response:
    try:
        ops = json.loads(slides)
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=422, detail=f"slides is not JSON: {error}") from error
    if not isinstance(ops, list) or any(not isinstance(op, dict) for op in ops):
        raise HTTPException(status_code=422, detail="slides must be a JSON array of objects")
    if template is None or not template.filename:
        bundled = read_template("Fusion-Master-PPTX.pptx")
        if bundled is None:
            raise HTTPException(
                status_code=404,
                detail="no template uploaded and the bundled Fusion-Master-PPTX.pptx is unavailable; set FUSION_OFFICE_TEMPLATES_DIR to the templates directory",
            )
        content, _meta = bundled
        name = "deck.pptx"
        log.info("pptx/build using the bundled Fusion master (no template uploaded)")
    else:
        content = await _read_limited(template)
        name = template.filename or "deck.pptx"
    try:
        # Default drops the template's own slides: the master is a style
        # source, its example pages must not ride into the generated deck.
        written = build_deck(
            content, ops, keep_template_slides=keep_template_slides.lower() in {"true", "1", "yes"}
        )
    except (
        PackageNotFoundError,
        PptxPackageNotFoundError,
        zipfile.BadZipFile,
        KeyError,
        ValueError,
    ) as error:
        raise _invalid("pptx", error) from error
    if wants_envelope(artifact_mode):
        preview = pptx_preview_text(parse_deck(written))
        log.info(
            "built pptx from template %s: %d bytes, %d slides (envelope)",
            name,
            len(written),
            len(ops),
        )
        return JSONResponse(envelope("pptx", name, written, preview))
    headers = {
        "X-Office-Doc-SHA256": hashlib.sha256(written).hexdigest(),
        "Content-Disposition": _content_disposition(name),
        "X-Office-Slide-Count": str(len(ops)),
    }
    return Response(content=written, media_type=PPTX_MIME, headers=headers)


# Bundled reference masters (templates/ at the repo root): the smart-office
# export flow fetches a master here and posts it back to /v1/pptx/build —
# the template part of that contract stays required. Fail loud when the
# masters are missing from the deployment.
@app.get("/v1/templates")
async def templates_list() -> JSONResponse:
    items = list_templates()
    if not items:
        raise HTTPException(
            status_code=404,
            detail=(
                "no master templates found; set FUSION_OFFICE_TEMPLATES_DIR to the"
                " directory holding the Fusion master files (templates/ in the repo)"
            ),
        )
    return JSONResponse({"ok": True, "templates": items})


@app.get("/v1/templates/{name}")
async def template_file(name: str) -> Response:
    found = read_template(name)
    if found is None:
        known = ", ".join(sorted(MASTER_FILES))
        raise HTTPException(
            status_code=404,
            detail=f"unknown or missing template {name!r}; known names: {known}",
        )
    data, meta = found
    headers = {
        "X-Office-Doc-SHA256": hashlib.sha256(data).hexdigest(),
        "Content-Disposition": _content_disposition(name),
    }
    return Response(content=data, media_type=meta["mime"], headers=headers)


@app.get("/v1/templates/{name}/tokens")
async def template_tokens(name: str) -> JSONResponse:
    from .master_templates import extract_tokens

    tokens = extract_tokens(name)
    if tokens is None:
        raise HTTPException(
            status_code=404,
            detail=f"cannot derive tokens from {name!r}; pass fusion-tokens.json or a bundled master name",
        )
    return JSONResponse({"ok": True, "tokens": tokens})


# Deterministic OOXML rule scorer (issue #91): fusion-bench (eval) and
# fusion-trainer (GRPO reward) share this endpoint so reward semantics cannot
# drift between measuring and training. Pass/fail only; integrity gates the
# rule group. xlsx rule pack first; docx/pptx follow the same shape.
REWARDS_MAX_RULES = get_env("FUSION_OFFICE_API_REWARDS_MAX_RULES", 256, cast=int)


@app.post("/v1/rewards/check")
async def rewards_check(
    file: Annotated[UploadFile, File()],
    fmt: Annotated[str, Form()] = "xlsx",
    rules: Annotated[str, Form()] = "[]",
    base_sha256: Annotated[str, Form()] = "",
) -> JSONResponse:
    if fmt != "xlsx":
        # docx/pptx rule packs are not implemented yet (#91 v1 scope) — a
        # silent score over an ungraded format would be worse than a 422.
        raise HTTPException(status_code=422, detail="fmt must be 'xlsx' in v1")
    try:
        specs = json.loads(rules)
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=422, detail=f"rules is not JSON: {error}") from error
    if not isinstance(specs, list) or any(not isinstance(s, dict) for s in specs):
        raise HTTPException(status_code=422, detail="rules must be a JSON array of objects")
    if len(specs) > REWARDS_MAX_RULES:
        raise HTTPException(status_code=422, detail=f"too many rules (max {REWARDS_MAX_RULES})")
    content = await _read_limited(file)
    if not content:
        raise HTTPException(status_code=422, detail="empty file")
    result = score_rules(content, specs)
    if base_sha256:
        result["base_sha256"] = base_sha256
    log.info(
        "rewards/check %s: %d rules, score=%.1f, integrity opens=%s",
        file.filename,
        len(specs),
        result["score"],
        result["integrity"]["opens"],
    )
    return JSONResponse(result)


# Office-file text extraction (#93): fusion-site's attachment route proxies
# this instead of parsing locally. 10 MB upload cap, 50k-char text cap — the
# honest-error contract from the site's reference implementation. 415 for a
# format we do not extract, 422 for a file that does not parse.
EXTRACT_MAX_BYTES = get_env("FUSION_OFFICE_API_EXTRACT_MAX_BYTES", 10 * 1024 * 1024, cast=int)


@app.post("/v1/extract")
async def extract_office_text(
    file: Annotated[UploadFile, File()],
    name: Annotated[str, Form()] = "",
) -> JSONResponse:
    filename = name or file.filename or ""
    try:
        fmt = detect_format(filename)
    except UnsupportedFormat as error:
        log.info("extract rejected %s: %s", filename, error)
        raise HTTPException(status_code=415, detail=str(error)) from error
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > EXTRACT_MAX_BYTES:
            log.warning("extract %s rejected: %d bytes over cap", filename, total)
            raise HTTPException(status_code=413, detail="file over 10MB extract cap")
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise HTTPException(status_code=422, detail="empty file")
    try:
        result = extract_text(content, fmt, filename)
    except (
        PackageNotFoundError,
        PptxPackageNotFoundError,
        zipfile.BadZipFile,
        KeyError,
        ValueError,
    ) as error:
        raise _invalid(fmt, error) from error
    log.info(
        "extract %s (%s): %d chars, %d pages, truncated=%s",
        filename,
        fmt,
        result["chars"],
        len(result["pages"]),
        result["truncated"],
    )
    return JSONResponse(result)


# App-reported outcome sink (#33): one JSONL file in the rollout-tap schema
# fusion-trainer's rollout_ingest already reads.
OUTCOME_SINK = Path(get_env("FUSION_OFFICE_API_OUTCOME_SINK", str(default_sink())))


@app.post("/v1/outcomes", status_code=202)
async def outcomes_report(request: Request) -> dict[str, str]:
    try:
        record = await request.json()
    except Exception as error:
        raise HTTPException(status_code=422, detail=f"body is not JSON: {error}") from error
    invalid = validate_record(record)
    if invalid:
        log.warning("rejected outcome record: %s", invalid)
        raise HTTPException(status_code=422, detail=invalid)
    try:
        append_record(OUTCOME_SINK, record)
    except OSError as error:
        log.error("outcome sink write failed (%s): %s", OUTCOME_SINK, error)
        raise HTTPException(status_code=500, detail="outcome sink write failed") from error
    log.info("recorded outcome %s: %s", record["rollout_id"], record["outcome"]["signal"])
    return {"accepted": record["rollout_id"]}


# Registered as fusion-office-api in architecture/port-registry.yaml (issue #3:
# 11520 collided with ai-apparelmockup; never default onto another service's port).
DEFAULT_PORT = 11492


def run() -> None:
    port = service_port("office-api", default=DEFAULT_PORT)
    try:
        import setproctitle

        setproctitle.setproctitle(f"fusion-office-api serve :{port}")
    except Exception:
        log.debug("setproctitle unavailable, process title stays default", exc_info=True)
    log.info("starting fusion-office-api on 127.0.0.1:%d", port)
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    run()
