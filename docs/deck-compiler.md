---
doc_id: fusion-office/deck-compiler
product: fusion-office
class: app
entry: developer
doc_type: guide
title: { zh: "DeckAST 确定性编译器 API", en: "DeckAST deterministic compiler API" }
audience: developer
status: stable
version: 1.0.0
created: 2026-12-14
updated: 2026-12-14
owner: "@dahai"
source_of_truth:
  - services/office-api/src/office_api/deck_ast.py
  - services/office-api/src/office_api/deck_service.py
---

# DeckAST deterministic compiler API

fusion-office implements the document-engine contract from
`architecture/intelligent-office-20260-1214.md`: upstream agents (cowork,
agent-studio) own conversation and research; this service only compiles
declared slide semantics into PPTX deterministically.

## Contract

1. `GET /v1/decks/schema` — compiler self-description: themes, per-layout
   char budgets, the full DeckAST JSON schema, diagnostic codes, patch ops.
   Agents call this before generating an AST.
2. `POST /v1/decks/compile` — body `{ast, options}`. Options:
   `strict_mode` (reject on any error diagnostic), `auto_shrink_font`,
   `min_font_pt`. Returns deck_id, revision, artifact (path, size, sha256),
   slide_manifest with per-slide content hashes, diagnostics and metrics.
3. `GET /v1/decks/{deck_id}/manifest` — latest revision + per-slide hashes.
4. `PATCH /v1/decks/{deck_id}/slides` — body `{expected_revision, operations}`.
   Ops: `replace_slide`, `delete_slide`, `insert_after`, `insert_before`,
   `move_slide`. Conflicts answer `409 E_REVISION_MISMATCH` with the live
   manifest; unknown slide ids answer `404 E_SLIDE_ID_NOT_FOUND`.
5. `POST /v1/decks/{deck_id}/preview` — renders PNG proofs for selected
   slide ids through LibreOffice headless + pdftoppm. Hosts without the
   binaries answer `503 E_RENDER_POOL_UNAVAILABLE` honestly.
6. `GET /v1/decks/{deck_id}/artifact` — download the compiled pptx bytes.

## Guarantees

- Upstream ASTs never carry coordinates; the renderer fixes all geometry
  from theme tokens (`exec_light`, `tech_dark`, `academic_clean`) with
  WCAG AA accent validation at schema level.
- Deterministic lint before render: dimension caps, char budgets,
  consecutive-layout runs, citation presence on data layouts.
- Overlap detection: pairwise bounding-box intersection on every page is a
  hard `E_RENDER_OVERLAP`.
- Store: state + artifacts under `FUSION_OFFICE_API_DECKS_DIR` (default
  `data/decks` in the deploy root), last 5 revisions retained per deck.
