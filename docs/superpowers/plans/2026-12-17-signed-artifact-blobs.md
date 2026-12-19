---
doc_id: fusion-office/guide
product: fusion-office
class: app
entry: developer
doc_type: guide
title: { zh: "签名制品 Blob 实施计划", en: "Signed Artifact Blobs Implementation Plan" }
audience: maintainer
status: draft
version: 0.1.0
updated: 2026-12-17
owner: "@dahai"
source_of_truth:
  - docs/superpowers/plans/2026-12-17-signed-artifact-blobs.md
---

# Signed Artifact Blobs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship opaque, tenant-scoped, expiring HTTP blob URLs for deck PPTX and preview PNG artifacts with verified downloads.

**Architecture:** Persist blob descriptors in the existing private deck state, mint HMAC-scoped URLs with the identity key, and resolve them through a new authenticated artifact route. Keep compatibility URI aliases while adding the new ids and URLs to HTTP and MCP responses.

**Tech Stack:** Python 3.12, FastAPI, FastMCP, pytest, httpx, standard-library HMAC/base64/json.

**Spec:** `docs/superpowers/specs/2026-12-17-signed-artifact-blobs-design.md`

## Global Constraints

- Preserve #143 owner, ACL, admin override and legacy quarantine checks.
- Reuse `FUSION_OFFICE_IDENTITY_HMAC_KEY`; never expose it in responses or logs.
- Default signed URL lifetime is 300 seconds; artifact ids are UUID4 hex.
- Compatibility fields `pptx_uri` and `image_uri` remain during migration.
- Do not modify repositories outside `fusion-office`.
- Use four-space indentation, no docstrings and English comments/logs.
- GPU use is allowed, but this change requires no model calls.

## Review Focus

- Expired or malformed credentials must fail with controlled 401 responses, not tracebacks (`test_artifact_auth_rejects_expired_and_malformed`).
- A valid URL for tenant A must not disclose tenant B bytes or metadata (`test_artifact_url_is_tenant_scoped`).
- Renamed, missing or tampered files must fail visibly and never return a mismatched digest (`test_artifact_detects_storage_digest_mismatch`).
- Old revision artifacts and cached preview pages must resolve to the exact registered kind/revision (`test_patch_registers_new_blob_and_keeps_revision_binding`).
- MCP preview must never return a host path even when rendering fails or returns unusual page names (`test_render_preview_uses_returned_png_paths`).

---

### Task 1: Blob token and verified-download primitives

**Files:**
- Create: `services/office-api/src/office_api/artifact_blobs.py`
- Create: `services/office-api/tests/test_artifact_blobs.py`

**Interfaces:**
- Produces: `ArtifactAccessError`, `ArtifactIntegrityError`, `create_artifact_token(artifact_id, tenant_id, expires=None)`, `verify_artifact_token(token, artifact_id, tenant_id)`, `signed_artifact_query(artifact_id, tenant_id, expires=None)`, `verify_signed_query(artifact_id, tenant_id, expires, signature)`, and `download_verified(url, expected_sha256, fetch, attempts=2) -> bytes`.
- Tokens and query credentials bind artifact id, tenant id and integer expiry using the identity HMAC key.

- [ ] **Step 1: Write failing tests** for round-trip tokens, wrong artifact/tenant/signature, expiry, malformed input, missing/short identity key, correct verified download, one retry after digest mismatch and terminal `ArtifactIntegrityError`.
- [ ] **Step 2: Run** `cd services/office-api && python -m pytest tests/test_artifact_blobs.py -q`; expected import failure because `artifact_blobs` does not exist.
- [ ] **Step 3: Implement primitives** with constant-time digest comparison, strict base64/JSON/integer validation and a caller-supplied `fetch(url) -> bytes` helper that returns the second valid response or raises.
- [ ] **Step 4: Rerun** the focused tests; expected all pass.
- [ ] **Step 5: Commit** the tested primitives with `feat(office-api): add signed artifact blob primitives (#142)`.

### Task 2: Persistent descriptors and compile/patch blob responses

**Files:**
- Modify: `services/office-api/src/office_api/deck_service.py`
- Modify: `services/office-api/tests/test_deck_service.py`
- Modify: `services/office-api/tests/test_deck_identity.py`

**Interfaces:**
- Consumes: Task 1 signed query functions.
- Produces: `register_artifact(deck_id, revision, kind, path, tenant_id, owner_id, dpi=None) -> dict`, `read_blob(artifact_id, tenant_id, caller=None) -> tuple[dict, bytes]`, and `artifact_response_fields(descriptor, tenant_id) -> dict`.
- Descriptor fields: `artifact_id`, `deck_id`, `revision`, `kind` (`pptx` or `png`), `tenant_id`, `owner_id`, `path` (relative to the deck workspace), `sha256`, `size_bytes`, `mime`, optional `dpi` and `page_index`.

- [ ] **Step 1: Write failing tests** asserting compile and patch return `pptx_artifact_id`, `pptx_url`, `sha256`, opaque 32-character ids, no absolute paths and descriptors persisted with 0600 state permissions.
- [ ] **Step 2: Add failing authorization tests** for unknown ids, cross-tenant reads, expired/malformed query credentials, caller mismatch, legacy quarantine and storage digest mismatch.
- [ ] **Step 3: Run focused tests** and confirm failures name the missing fields/methods.
- [ ] **Step 4: Implement descriptor registration/resolution** with path containment checks, exact revision/kind binding, current deck authorization, file digest verification and logged denials. Pruning a revision also removes its descriptors.
- [ ] **Step 5: Add blob fields to compile/patch responses**, retaining `pptx_uri` as the compatibility resource path.
- [ ] **Step 6: Rerun focused tests** and confirm green.
- [ ] **Step 7: Commit** with `feat(office-api): register tenant-bound deck blobs (#142)`.

### Task 3: HTTP blob route and signed preview URLs

**Files:**
- Modify: `services/office-api/src/office_api/main.py`
- Create: `services/office-api/tests/test_artifact_http.py`
- Modify: `services/office-api/tests/test_deck_http.py`

**Interfaces:**
- Consumes: Task 2 `read_blob` and `register_artifact`.
- Produces: `GET /v1/artifacts/{artifact_id}` supporting signed query credentials or `Authorization: Bearer <token>`; preview response fields `png_artifact_id`, `png_url`, `sha256` and compatibility `image_uri`.
- Blob headers: `Content-SHA256`, `X-Artifact-Deck-Id`, `X-Artifact-Revision`, `Content-Type` and `Cache-Control: private, no-store`.

- [ ] **Step 1: Write failing HTTP tests** for PPTX/PNG successful downloads, exact headers, Bearer token support, expired/malformed 401, cross-tenant 403, unknown 404, digest mismatch 409 and response bodies without host paths.
- [ ] **Step 2: Run** `python -m pytest tests/test_artifact_http.py -q`; expected 404/missing-field failures.
- [ ] **Step 3: Implement the route** with deterministic exception mapping and no path leakage; authorize both credential forms and reject contradictory caller/tenant context.
- [ ] **Step 4: Register preview PNG descriptors** only after successful rendering and add signed fields for each requested page. Set preview directories/files to private permissions.
- [ ] **Step 5: Rerun artifact and deck HTTP tests**; expected all pass.
- [ ] **Step 6: Commit** with `feat(office-api): serve signed deck artifact blobs (#142)`.

### Task 4: MCP parity and consumer migration

**Files:**
- Modify: `services/office-api/src/office_api/mcp_binding.py`
- Modify: `services/office-api/tests/test_mcp_binding.py`
- Modify: `services/office-api/README.md`
- Modify: `docs/deck-compiler.md`
- Modify: `README.md`
- Modify: `README_CN.md`
- Modify: `CHANGELOG.md`
- Modify: `CLAUDE.md`
- Modify: `docs/deploy.md`

**Interfaces:**
- Produces the same compile/patch/preview blob fields over MCP and documents exact URL/header/client-verification behavior.

- [ ] **Step 1: Update MCP tests first** to require `png_artifact_id`, signed `png_url`, digest and no host path; preserve telemetry assertions.
- [ ] **Step 2: Run focused MCP tests** and confirm old `str(png)` behavior fails.
- [ ] **Step 3: Register and return MCP preview blobs** through the same service methods, without duplicating signing logic.
- [ ] **Step 4: Document the contract**, compatibility aliases, five-minute expiry, retry-once integrity rule, identity EnvironmentFile deployment and upstream fusion-site/VisualQA migration requirement.
- [ ] **Step 5: Run** `python -m pytest tests -q`; expected full office-api suite green.
- [ ] **Step 6: Commit** with `feat(office-api): expose signed preview blobs over MCP (#142)` and `docs: document signed artifact blob contract (#142)` if docs remain separate.

### Task 5: Review, ship, deploy and release

**Files:**
- Create: review/test receipts under `.gstack/tmp/` as required by the ship workflow.
- No version file bump; repository is `NO_VERSION` and changelog stays under `[Unreleased]` until tagging.

- [ ] **Step 1: Run repository verification:** `npm run build` and the root capped-worker `npm test`; fix every failure, including unrelated failures, and retain final logs.
- [ ] **Step 2: Run the required pre-landing review** including edge-case audit and outside-voice status. Fix all verified CRITICAL findings and rerun affected tests. Do not claim outside-voice coverage if Codex remains unavailable.
- [ ] **Step 3: Push `feat/142-signed-artifact-blobs`**, create PR with `Refs #142`, wait for all required CI and nightly checks, then merge into `main` only when green.
- [ ] **Step 4: Deploy the merged SHA to `tx-sh` and `ops@47.82.117.121`**, including source/templates, non-editable install, identity EnvironmentFile, `DEPLOY_ID` and systemd `deploy-id.conf`. Run `scripts/check_deploy.py --expect <sha>` for both hosts.
- [ ] **Step 5: Run production probes** for owner PPTX download, preview PNG if LibreOffice is available, expired/malformed token, cross-tenant denial, SHA-256 headers and verified-download retry behavior where safely injectable locally. Clean all created decks and never print secrets.
- [ ] **Step 6: Create and push the next patch tag after `v0.1.58`**, verify the release workflow and all four assets, close #142 with exact evidence and explicit upstream fusion-site/VisualQA dependency.
- [ ] **Step 7: File or update the upstream integration issue** using an allowed GitHub workflow if auto mode blocks the GitHub tools; do not bypass denied tools. Record any blocked upstream action rather than claiming completion.
