# MCP binding tests (spec mcp section): 5 tools, structured 409 payload.
import asyncio
import tempfile
from pathlib import Path

import pytest
from fastmcp import Client

from office_api.deck_service import DeckCompilerService
from office_api.mcp_binding import build_mcp_server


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


@pytest.fixture
def mcp():
    with tempfile.TemporaryDirectory() as td:
        yield build_mcp_server(DeckCompilerService(Path(td)))


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def test_five_tools_registered(mcp) -> None:
    async def go():
        async with Client(mcp) as c:
            return [t.name for t in await c.list_tools()]
    names = _run(go())
    assert names == ["office_get_deck_schema", "office_compile_deck",
                     "office_render_preview", "office_patch_slide", "office_get_manifest"]


def test_schema_tool_returns_budgets(mcp) -> None:
    async def go():
        async with Client(mcp) as c:
            return (await c.call_tool("office_get_deck_schema", {"job_id": "j1"})).data
    data = _run(go())
    assert "kpi_grid" in data["layout_budgets"]


def test_compile_and_manifest_roundtrip(mcp) -> None:
    async def go():
        async with Client(mcp) as c:
            compiled = (await c.call_tool("office_compile_deck",
                {"job_id": "j2", "ast": _matrix_ast()})).data
            manifest = (await c.call_tool("office_get_manifest",
                {"job_id": "j3", "deck_id": compiled["deck_id"]})).data
            return compiled, manifest
    compiled, manifest = _run(go())
    assert compiled["deck_id"].startswith("dk_")
    assert manifest["slides"][0]["slide_id"] == "s1"


def test_patch_revision_mismatch_structured_409(mcp) -> None:
    async def go():
        async with Client(mcp) as c:
            compiled = (await c.call_tool("office_compile_deck",
                {"job_id": "j4", "ast": _matrix_ast()})).data
            return (await c.call_tool("office_patch_slide",
                {"job_id": "j5", "deck_id": compiled["deck_id"], "expected_revision": 99,
                 "operations": [{"op": "delete_slide", "slide_id": "s1"}]})).data
    data = _run(go())
    assert data["error"] == "E_REVISION_MISMATCH"
    assert data["latest_revision"] == 1
    assert data["slide_manifest"][0]["slide_id"] == "s1"
