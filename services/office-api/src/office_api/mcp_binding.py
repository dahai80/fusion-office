# Spec MCP binding: FastMCP server named fusion-office exposing the deck
# compiler as 5 tools. Mounted at /mcp by main.py (streamable_http_app).
# job_id is always the first tool parameter for cross-service tracing.
from __future__ import annotations

import logging

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers

from .deck_ast import RevisionMismatchError
from .deck_service import DeckCompilerService
from .identity import authenticate

log = logging.getLogger("office_api.mcp_binding")


def _caller():
    return authenticate(get_http_headers())


def build_mcp_server(service: DeckCompilerService) -> FastMCP:
    mcp = FastMCP("fusion-office")

    @mcp.tool
    def office_get_deck_schema(job_id: str) -> dict:
        log.info("mcp office_get_deck_schema job_id=%s", job_id)
        from .deck_ast import DIAGNOSTIC_CODES, LAYOUT_BUDGETS
        return {"layout_budgets": LAYOUT_BUDGETS, "diagnostic_codes": DIAGNOSTIC_CODES}

    @mcp.tool
    def office_compile_deck(job_id: str, ast: dict, strict_mode: bool = False, auto_shrink: bool = True, min_font_pt: float = 11.0) -> dict:
        log.info("mcp office_compile_deck job_id=%s", job_id)
        return service.compile_deck(ast, strict_mode=strict_mode, auto_shrink=auto_shrink, min_font_pt=min_font_pt, caller=_caller())

    @mcp.tool
    def office_render_preview(job_id: str, deck_id: str, slide_ids: list[str] | None = None, dpi: int = 150) -> dict:
        log.info("mcp office_render_preview job_id=%s deck=%s", job_id, deck_id)
        state = service._load_state_for(deck_id, _caller(), "render_preview")
        manifest = service.get_manifest(deck_id, _caller())
        import asyncio
        import time

        from .deck_preview import render_pages
        from .deck_render import FULL_BLEED_LAYOUTS
        from .deck_telemetry import compute_visual_telemetry
        from .deck_tokens import THEME_REGISTRY, hex_to_rgb
        theme_id = state["theme"]["theme_id"]
        bg_rgb = hex_to_rgb(THEME_REGISTRY[theme_id].bg)
        out_dir = service._deck_dir(deck_id) / "previews" / f"r{state['revision']}" / f"dpi{dpi}"
        started = time.perf_counter()
        pngs_exist = {m["slide_id"]: (out_dir / f"p{m['page_index']:02d}.png").is_file()
                      for m in manifest["slides"] if not slide_ids or m["slide_id"] in slide_ids}
        cache_hits = sum(1 for v in pngs_exist.values() if v)
        if cache_hits < len(pngs_exist):
            pngs = asyncio.run(render_pages(
                service._deck_dir(deck_id) / f"{deck_id}_r{state['revision']}.pptx",
                out_dir, dpi))
            # render_pages returns the actual pdftoppm paths (stem includes
            # "_rN", page number not zero-padded); use them directly — the
            # HTTP route does the same. Guessing the constructed name here
            # broke the rename glob (issue #133).
            for i, src in enumerate(pngs, start=1):
                src.rename(out_dir / f"p{i:02d}.png")
        out_dir.chmod(0o700)
        for png in out_dir.glob("p*.png"):
            png.chmod(0o600)
        render_ms = int((time.perf_counter() - started) * 1000)
        renders = []
        for m in manifest["slides"]:
            if slide_ids and m["slide_id"] not in slide_ids:
                continue
            png = out_dir / f"p{m['page_index']:02d}.png"
            with png.open("rb") as fh:
                tel = compute_visual_telemetry(fh.read(), bg_rgb,
                    full_bleed=m["layout"] in FULL_BLEED_LAYOUTS)
            descriptor = service.register_artifact(
                deck_id, state["revision"], "png", png,
                state["tenant_id"], state["owner_id"], dpi=dpi, page_index=m["page_index"],
            )
            renders.append({"page_index": m["page_index"], "slide_id": m["slide_id"],
                            **service.artifact_response_fields(descriptor, state["tenant_id"]),
                            "image_uri": f"/v1/decks/{deck_id}/preview/r{state['revision']}/dpi{dpi}/p{m['page_index']:02d}.png",
                            "visual_telemetry": tel})
        log.info("mcp preview job_id=%s: %d pages %d ms", job_id, len(renders), render_ms)
        return {"deck_id": deck_id, "revision": state["revision"], "cache_hits": cache_hits,
                "render_ms": render_ms, "width_px": int(12.8 * dpi), "renders": renders}

    @mcp.tool
    def office_patch_slide(job_id: str, deck_id: str, expected_revision: int, operations: list[dict]) -> dict:
        log.info("mcp office_patch_slide job_id=%s deck=%s", job_id, deck_id)
        try:
            return service.patch_slide(deck_id, expected_revision, operations, _caller())
        except RevisionMismatchError as error:
            return {
                "error": "E_REVISION_MISMATCH",
                "latest_revision": error.latest_revision,
                "slide_manifest": error.slide_manifest,
            }

    @mcp.tool
    def office_get_manifest(job_id: str, deck_id: str) -> dict:
        log.info("mcp office_get_manifest job_id=%s deck=%s", job_id, deck_id)
        return service.get_manifest(deck_id, _caller())

    return mcp
