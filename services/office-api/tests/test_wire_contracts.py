from __future__ import annotations

from fastapi.testclient import TestClient
from fusion_contracts import CONTRACTS_DIR

from office_api import main
from office_api.deck_ast import DeckAST


def test_contract_schema_serves_packaged_canonical_bytes(client: TestClient) -> None:
    response = client.get("/v1/contracts/deck_ast")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.content == (CONTRACTS_DIR / "deck_ast.json").read_bytes()


def test_contract_schema_rejects_unlisted_name(client: TestClient) -> None:
    response = client.get("/v1/contracts/not-a-contract")
    assert response.status_code == 404
    assert response.json()["detail"] == "unknown contract 'not-a-contract'"


def test_canonical_schema_does_not_replace_compiler_model() -> None:
    assert main.DeckAST is DeckAST
    assert main.DeckAST.__module__ == "office_api.deck_ast"
