---
doc_id: fusion-office/guide
product: fusion-office
class: app
entry: developer
doc_type: guide
title: { zh: "签名制品 Blob 设计", en: "Signed Artifact Blob Design" }
audience: maintainer
status: draft
version: 0.1.0
updated: 2026-12-17
owner: "@dahai"
source_of_truth:
  - docs/superpowers/specs/2026-12-17-signed-artifact-blobs-design.md
---

# Signed Artifact Blob Design

Date: 2026-12-17
Issue: #142

## Intent

Replace host-dependent deck artifact references with opaque, authenticated HTTP blob URLs. Downloads must carry an integrity digest and remain bound to the tenant that created the deck.

## Goals

- Compile and patch responses include `pptx_artifact_id` and a signed blob URL.
- HTTP and MCP preview responses include `png_artifact_id` and a signed blob URL per page.
- `GET /v1/artifacts/{artifact_id}` validates artifact identity, revision, kind, tenant and expiry.
- Downloads return `Content-SHA256`, `X-Artifact-Deck-Id`, `X-Artifact-Revision` and the correct MIME type.
- A shared download helper verifies SHA-256, retries one mismatch, then raises an explicit integrity error.
- Existing `pptx_uri` and `image_uri` fields remain as compatibility aliases during migration.

## Non-goals

- Do not change fusion-site or other repositories from this checkout.
- Do not introduce a second identity secret or a public unauthenticated artifact route.
- Do not replace the existing deck workspace with SQLite in this issue.
- Do not implement a new browser UI or a model-driven artifact workflow.

## Constraints

- Reuse `FUSION_OFFICE_IDENTITY_HMAC_KEY`; the key must never enter logs or browser bundles.
- Preserve #143 owner/ACL/admin and legacy quarantine behavior.
- Artifact ids are random UUID4 hex values and carry no filesystem information.
- Signed links use a five-minute default lifetime and the existing identity HMAC key.
- Code, comments, logs and GitHub artifacts are English-only.

## Approaches

### Selected: persistent blob descriptors plus scoped HMAC URLs

Store artifact descriptors in each deck's existing private state. A descriptor maps an opaque id to deck, revision, kind, path metadata, tenant and digest. Signing authenticates the artifact id, tenant and expiry. The blob route resolves the descriptor, rechecks current deck authorization and streams bytes with integrity headers.

This gives stable ids, revocation through deck authorization and no duplicate blob storage. It also works for both PPTX revisions and cached preview pages.

### Rejected: derive the blob path only from token claims

This avoids descriptor storage but exposes revision/path semantics in every token and cannot distinguish independently created preview artifacts cleanly. It also makes revocation and artifact enumeration harder to audit.

### Rejected: copy every artifact into a second global blob store

This simplifies lookup but duplicates large PPTX and PNG files, adds cleanup and consistency failure modes, and does not improve authorization over descriptor-based lookup.

## Design

- Add `artifact_blobs.py` with descriptor validation, token creation/verification, URL creation and `download_verified` helper.
- Extend `DeckCompilerService` with descriptor registration and blob resolution methods. Compile, patch and preview register descriptors before returning them.
- Signed URL form: `/v1/artifacts/{artifact_id}?tenant_id={tenant}&expires={unix}&signature={hex}`.
- Accept either the signed URL parameters or `Authorization: Bearer <token>` on the blob route. A token carries artifact id, tenant id and expiry using compact base64url JSON plus HMAC-SHA256.
- Blob reads always load the deck state and enforce current caller/tenant authorization. Signed tenant credentials authorize only that tenant; an accompanying caller header must match and pass owner/ACL/admin checks.
- Reject malformed, expired, cross-tenant and unknown artifacts without revealing host paths.
- Return `Content-SHA256` computed from the bytes actually served and verify it against the registered digest before responding.
- Preview registration covers only requested pages and preserves revision and dpi metadata.
- MCP returns the same HTTP resource URLs, never `str(Path)` values.
- Update tests for success, malformed ids/tokens, expiry, cross-tenant access, tampering, digest mismatch retry and legacy deck authorization.
- Update English and Chinese user docs, deck compiler contract, changelog and deployment notes.

## Upstream integration

fusion-site BFF and external VisualQA consumers must switch to the new URL fields and use the verification helper or equivalent logic. That work requires an upstream issue and production coordination; it cannot be implemented from this repository. This issue completes the office-api/MCP producer contract and a local verified consumer helper, while documenting the upstream dependency.

## Verification

Run focused artifact tests, the complete office-api suite, the repository JavaScript build/tests, review, production owner/cross-tenant/expiry/integrity probes on both VPS hosts, then release all four platform assets. No production host paths may appear in new API responses.
