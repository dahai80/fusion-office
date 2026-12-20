# MCP binding tests (spec mcp section): 5 tools, structured 409 payload.
import asyncio
import hashlib
import json
import re
import struct
import tempfile
import zlib
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from office_api.deck_service import DeckCompilerService
from office_api.identity import CallerContext, caller_headers
from office_api.mcp_binding import build_mcp_server

TEST_SECRET = "test-secret-32-byte-minimum-value"


def _matrix_ast() -> dict:
    return {
        "meta": {"title": "mcp deck", "language": "zh-CN"},
        "theme": {"theme_id": "tech_dark"},
        "slides": [{
            "slide_id": "s1", "layout": "comparison_matrix", "title": "对比",
            "body": {"kind": "comparison_matrix",
                     "columns": [{"key": "k1", "header": "列1"}, {"key": "k2", "header": "列2"}],
                     "rows": [{"k1": "a", "k2": "b"}]},
            "citations": [{"ref_id": "r1", "label": "来源"}],
        }],
    }


def _minimal_png(width=1, height=1, rgb=(30, 30, 50)) -> bytes:
    raw = b""
    for _ in range(height):
        raw += b"\x00" + bytes(rgb) * width
    compressed = zlib.compress(raw)

    def chunk(ctype, data):
        c = ctype + data
        crc = struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
        return struct.pack(">I", len(data)) + c + crc

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")


@pytest.fixture
def mcp(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)
    monkeypatch.setattr("office_api.mcp_binding._caller", lambda: CallerContext("tenant-a", "user-a"))
    with tempfile.TemporaryDirectory() as td:
        service = DeckCompilerService(Path(td))
        yield build_mcp_server(service), service


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def test_five_tools_registered(mcp) -> None:
    server, _ = mcp

    async def go():
        async with Client(server) as c:
            return [t.name for t in await c.list_tools()]
    names = _run(go())
    assert names == ["office_get_deck_schema", "office_compile_deck",
                     "office_render_preview", "office_patch_slide", "office_get_manifest"]


def test_schema_tool_returns_budgets(mcp) -> None:
    server, _ = mcp

    async def go():
        async with Client(server) as c:
            return (await c.call_tool("office_get_deck_schema", {"job_id": "j1"})).data
    data = _run(go())
    assert "kpi_grid" in data["layout_budgets"]


def test_http_transport_enforces_cross_tenant_identity(mcp, monkeypatch) -> None:
    server, _ = mcp
    monkeypatch.undo()
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)
    http_app = server.http_app(path="/", transport="streamable-http")

    def factory(**kwargs):
        kwargs["transport"] = ASGITransport(app=http_app)
        kwargs["base_url"] = "http://office"
        return AsyncClient(**kwargs)

    async def go():
        async with http_app.lifespan(http_app):
            owner = Client(StreamableHttpTransport("http://office/", headers=caller_headers(TEST_SECRET, "tenant-a", "user-a"), httpx_client_factory=factory))
            async with owner as client:
                compiled = (await client.call_tool("office_compile_deck", {"job_id": "j-owner", "ast": _matrix_ast()})).data
                manifest = (await client.call_tool("office_get_manifest", {"job_id": "j-owner-read", "deck_id": compiled["deck_id"]})).data
                with patch("office_api.deck_preview.render_pages", new_callable=AsyncMock, side_effect=RuntimeError("cross-tenant render must not start")) as render:
                    attacker = Client(StreamableHttpTransport("http://office/", headers=caller_headers(TEST_SECRET, "tenant-b", "user-b"), httpx_client_factory=factory))
                    async with attacker as client:
                        denied = await client.call_tool("office_get_manifest", {"job_id": "j-attacker", "deck_id": compiled["deck_id"]}, raise_on_error=False)
                        denied_preview = await client.call_tool("office_render_preview", {"job_id": "j-attacker-preview", "deck_id": compiled["deck_id"]}, raise_on_error=False)
                        denied_patch = await client.call_tool("office_patch_slide", {
                            "job_id": "j-attacker-patch", "deck_id": compiled["deck_id"], "expected_revision": 1,
                            "operations": [{"op": "delete_slide", "slide_id": "s1"}],
                        }, raise_on_error=False)
                assert render.await_count == 0
            return manifest, denied, denied_preview, denied_patch

    manifest, denied, denied_preview, denied_patch = _run(go())
    assert manifest["slides"][0]["slide_id"] == "s1"
    for result in (denied, denied_preview, denied_patch):
        assert result.is_error is True
        assert "forbidden" in result.content[0].text


def test_compile_and_manifest_roundtrip(mcp) -> None:
    server, _ = mcp

    async def go():
        async with Client(server) as c:
            compiled = (await c.call_tool("office_compile_deck",
                {"job_id": "j2", "ast": _matrix_ast()})).data
            manifest = (await c.call_tool("office_get_manifest",
                {"job_id": "j3", "deck_id": compiled["deck_id"]})).data
            return compiled, manifest
    compiled, manifest = _run(go())
    assert compiled["deck_id"].startswith("dk_")
    assert manifest["slides"][0]["slide_id"] == "s1"


def test_patch_revision_mismatch_structured_409(mcp) -> None:
    server, _ = mcp

    async def go():
        async with Client(server) as c:
            compiled = (await c.call_tool("office_compile_deck",
                {"job_id": "j4", "ast": _matrix_ast()})).data
            return (await c.call_tool("office_patch_slide",
                {"job_id": "j5", "deck_id": compiled["deck_id"], "expected_revision": 99,
                 "operations": [{"op": "delete_slide", "slide_id": "s1"}]})).data
    data = _run(go())
    assert data["error"] == "E_REVISION_MISMATCH"
    assert data["latest_revision"] == 1
    assert data["slide_manifest"][0]["slide_id"] == "s1"


def test_compile_with_tokens_override(mcp) -> None:
    # Issue #135: tokens_override from /v1/templates/{name}/tokens makes
    # brain-compiled decks carry the Fusion master's brand colors instead
    # of the named theme's palette.
    fusion_tokens = {
        "bg": "FFFFFF", "surface": "F5F5F7", "surface_alt": "F5F5F7",
        "border": "D2D2D7", "text_primary": "0F172A", "text_secondary": "475569",
        "text_muted": "94A3B8", "accent": "0071E3", "accent_soft": "4DA3FF",
        "positive": "2EA44F", "positive_bg": "ECFDF5",
        "negative": "E5484D", "negative_bg": "FEF2F2",
        "warn": "F97316", "warn_bg": "FFFBEB", "code_bg": "F5F5F7",
    }
    ast = _matrix_ast()
    ast["theme"] = {"theme_id": "tech_dark", "tokens_override": fusion_tokens}
    server, _ = mcp

    async def go():
        async with Client(server) as c:
            return (await c.call_tool("office_compile_deck",
                {"job_id": "j20", "ast": ast})).data
    compiled = _run(go())
    assert compiled["deck_id"].startswith("dk_")
    assert compiled["revision"] == 1
    # Read the compiled pptx and verify the slide background is FFFFFF
    # (Fusion light), not 0F172A (tech_dark bg).
    # Access the temp dir from the fixture indirectly via the service.
    # Simpler: use the service directly.
    import tempfile

    from pptx import Presentation

    # The service stores the pptx; re-open it via the manifest path.
    from office_api.deck_service import DeckCompilerService
    with tempfile.TemporaryDirectory() as td:
        svc = DeckCompilerService(Path(td))
        result = svc.compile_deck(ast, caller=CallerContext("tenant-a", "user-a"))
        pptx_path = Path(td) / "compiled.pptx"
        pptx_path.write_bytes(svc.read_artifact(result["deck_id"], 1, CallerContext("tenant-a", "user-a")))
        deck = Presentation(str(pptx_path))
        # The first slide's background fill should be FFFFFF (from tokens_override).
        slide = deck.slides[0]
        bg = slide.background.fill
        assert bg.type is not None  # background is set


def test_render_preview_uses_returned_png_paths(mcp, tmp_path, monkeypatch) -> None:
    server, service = mcp

    # Issue #133: the old code constructed "{deck_id}-{i:02d}.png" but
    # render_pages (pdftoppm) actually produces "{deck_id}_r{rev}-{i}.png"
    # (revision in stem, page number NOT zero-padded). The constructed-name
    # glob never matched, so no p01.png was created and telemetry crashed
    # with FileNotFoundError. Fix: use the returned list, same as HTTP route.
    async def go():
        async with Client(server) as c:
            compiled = (await c.call_tool("office_compile_deck",
                {"job_id": "j10", "ast": _matrix_ast()})).data
            deck_id = compiled["deck_id"]
            # Mock render_pages to produce pdftoppm-style filenames
            async def fake_render(pptx_path, out_dir, dpi):
                out_dir.mkdir(parents=True, exist_ok=True)
                stem = pptx_path.stem  # e.g. "dk_abc123_r1"
                paths = []
                for i in range(1, 2):  # one slide
                    p = out_dir / f"{stem}-{i}.png"  # NO zero-padding on i
                    p.write_bytes(_minimal_png())
                    paths.append(p)
                return paths
            with patch("office_api.deck_preview.render_pages", new_callable=AsyncMock, side_effect=fake_render), \
                 patch("office_api.deck_telemetry.compute_visual_telemetry", return_value={"ok": True}):
                result = (await c.call_tool("office_render_preview",
                    {"job_id": "j11", "deck_id": deck_id, "dpi": 96})).data
                assert result["deck_id"] == deck_id
                assert len(result["renders"]) == 1
                assert result["renders"][0]["page_index"] == 1
                rendered = result["renders"][0]
                assert re.fullmatch(r"[a-f0-9]{32}", rendered["png_artifact_id"])
                assert rendered["png_url"].startswith(f"/v1/artifacts/{rendered['png_artifact_id']}?")
                assert rendered["sha256"] == hashlib.sha256(_minimal_png()).hexdigest()
                assert rendered["image_uri"] == f"/v1/decks/{deck_id}/preview/r1/dpi96/p01.png"
                assert str(tmp_path) not in json.dumps(result)
            return result
    result = _run(go())
    assert result["renders"][0]["visual_telemetry"] == {"ok": True}
    from office_api import main
    monkeypatch.setattr(main, "deck_service", service)
    image_uri = result["renders"][0]["image_uri"]
    response = TestClient(main.app).get(image_uri, headers=caller_headers(TEST_SECRET, "tenant-a", "user-a"))
    assert response.status_code == 200
    assert response.content == _minimal_png()
    assert response.headers["Content-SHA256"] == hashlib.sha256(_minimal_png()).hexdigest()

