---
doc_id: fusion-office/deck-compiler
product: fusion-office
class: app
entry: developer
doc_type: guide
title: { zh: "DeckAST 确定性编译器 API", en: "DeckAST deterministic compiler API" }
audience: developer
status: stable
version: 1.1.0
created: 2026-12-14
updated: 2026-12-15
owner: "@dahai"
source_of_truth:
  - services/office-api/src/office_api/deck_ast.py
  - services/office-api/src/office_api/deck_service.py
  - services/office-api/src/office_api/identity.py
  - services/office-api/src/office_api/deck_tokens.py
  - services/office-api/src/office_api/mcp_binding.py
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
   `min_font_pt`. Returns deck_id, revision, `pptx_artifact_id`, signed `pptx_url`,
   `sha256`, `size_bytes`, slide_manifest with per-slide content hashes,
   diagnostics and metrics. `pptx_uri` remains a compatibility alias.
3. `GET /v1/decks/{deck_id}/manifest` — latest revision + per-slide hashes.
4. `PATCH /v1/decks/{deck_id}/slides` — body `{expected_revision, operations}`.
   Exactly 4 ops: `replace_slide`, `delete_slide`, `insert_after`,
   `reorder_slides` (slide_ids must match the existing set exactly).
   Envelope maxItems 10. Conflicts answer `409 E_REVISION_MISMATCH` with the
   live manifest; unknown slide ids answer `404 E_SLIDE_ID_NOT_FOUND`.
   Patches are serialized per deck by an internal lock; candidate ASTs are
   validated on a copy, the stored AST is never polluted by a failed patch.
5. `POST /v1/decks/{deck_id}/preview` — renders PNG proofs through
   LibreOffice headless + pdftoppm (async pool, 2 concurrent conversions,
   60 s default cap (`FUSION_OFFICE_API_RENDER_TIMEOUT_S`), throwaway profile per call). `dpi` is whitelisted to
   96/150/200 (else 422). Cached per (revision, dpi) page file; the
   response carries `cache_hits`, `render_ms`, `width_px`, an `X-Job-Id`
   header and per-slide `visual_telemetry`
   (whitespace_ratio, margin_violation, estimated_overlap_pairs,
   min_rendered_font_pt). Each render also carries `png_artifact_id`, signed
   `png_url`, `sha256` and `size_bytes`; `image_uri` remains a compatibility
   alias. Hosts without the binaries answer `503 E_RENDER_POOL_UNAVAILABLE`
   honestly.
6. `GET /v1/decks/{deck_id}/artifact` — authenticated compiled pptx bytes.
7. `GET /v1/artifacts/{artifact_id}` — signed, tenant-bound blob access for
   registered revision PPTX and preview PNG files. Accept either the returned
   `?tenant_id=...&expires=...&signature=...` query (default lifetime 300
   seconds) or `Authorization: Bearer <artifact-token>`. If `X-Fusion-Caller`
   accompanies signed credentials it must match the same tenant and pass current
   owner/ACL/admin checks. Quarantined legacy records stay denied. Responses
   carry the exact MIME, `Content-SHA256`, `X-Artifact-Deck-Id`,
   `X-Artifact-Revision`, and `Cache-Control: private, no-store`; consumers
   verify the body against the digest. `office_api.artifact_blobs.download_verified`
   retries one digest mismatch and then raises `ArtifactIntegrityError`. Invalid
   or expired credentials answer `401 E_ARTIFACT_AUTH`, tenant mismatch `403`,
   unknown ids `404`, and stored-content integrity failures `409
   E_ARTIFACT_INTEGRITY`. No host filesystem path is returned.

Canonical cross-repository wire schemas are available separately at
`GET /v1/contracts/{name}`. They come byte-for-byte from the `fusion-contracts`
package manifest allowlist; unknown names return `404`. They do not replace the
stricter local compiler models or `/v1/decks/schema` above.

## Tenant-bound caller identity

All routes above except `GET /v1/decks/schema`, and all stateful MCP tools,
require `X-Fusion-Caller`: `<base64url-json>.<hex-hmac-sha256>`. Claims are
`tenant_id`, `owner_id`, `role`, and integer `exp`; HMAC key comes from
`FUSION_OFFICE_IDENTITY_HMAC_KEY` (minimum 32 bytes). The trusted BFF/shell
mints the header server-side after authentication; browser headers are not an
identity source. Missing/invalid/expired credentials return `401`; cross-tenant
access returns `403` and an audit event with caller, deck id, operation, and
timestamp.

Compilation binds `tenant_id`, `owner_id`, `created_at`, and `acl` to the deck.
The same-tenant owner or ACL member may access it; explicit `role=admin` allows
cross-tenant operations. Records missing tenant/owner are quarantined from
every caller, including admins, until a future claim flow exists. Start-up
fails without the HMAC key; use environment secrets or the gitignored
`services/office-api/.env.local`, never a browser bundle.

## MCP binding

The same capability is exposed as MCP tools on the FastMCP server
`fusion-office`, mounted at `/mcp` (streamable HTTP). Tools, each taking
`job_id` first for tracing:

| Tool | Purpose |
|------|---------|
| `office_get_deck_schema` | budgets + diagnostic codes |
| `office_compile_deck` | AST → deck, same options as HTTP |
| `office_render_preview` | PNG proofs + visual telemetry |
| `office_patch_slide` | revision-locked patch; stale revisions return a structured `{error: E_REVISION_MISMATCH, latest_revision, slide_manifest}` payload instead of an error |
| `office_get_manifest` | latest revision + per-slide hashes |

## Guarantees

- Upstream ASTs never carry coordinates; the renderer fixes all geometry
  from 16-slot theme tokens (`exec_light`, `tech_dark`, `academic_clean`)
  on the spec canvas 12.8 x 7.2 in (1920 x 1080 @ 150 dpi, 1:1), with
  WCAG AA accent contrast validation at schema level.
- Deterministic lint before render: layout dimension floors and caps
  (kpi 3-4 cards, timeline 3-5 milestones, two-column 5 items/pane,
  chart values == categories, arch edges must reference declared nodes),
  char budgets with 1.6x escalation to `E_FONT_BELOW_FLOOR`,
  consecutive-layout runs, citation presence on data layouts.
- Overlap detection: pairwise bounding-box intersection on every page is a
  hard `E_RENDER_OVERLAP`; per-slide render stats (min font, overlap
  pairs) feed the preview visual telemetry.
- Store: state + artifacts under `FUSION_OFFICE_API_DECKS_DIR` (default
  `data/decks` in the deploy root), last 5 revisions retained per deck.
