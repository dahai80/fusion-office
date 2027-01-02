---
doc_id: fusion-office/changelog
product: fusion-office
class: app
entry: guided-ui
doc_type: changelog
title: { zh: "变更日志", en: "Changelog" }
audience: end-user
status: draft
version: 0.1.0
updated: 2026-11-07
owner: "@dahai"
source_of_truth:
  - CHANGELOG.md
---

# Changelog

All notable changes to fusion-office are documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.66] - 2027-01-02

### Added
- HarmonyOS HAP shell (`harmony/`, issue #165 Phase 3): native home page plus
  one ArkWeb `Web` component per app, backed by a loopback HTTP server bound
  to `127.0.0.1` (ports 18480-18489) that serves the five staged app dists
  from rawfile. Staging is `npm run harmony:build`; the HAP builds unsigned
  via hvigorw and is signed outside hvigor by `harmony/sign_hap.sh` (this
  hvigor only accepts DevEco-encrypted password ciphertext, errors
  00303116/00303117). Verified on emulator: all five apps load with HTTP 200
  from loopback, and the app survives force-stop + relaunch.
- Documents knowledge-base authoring (issue #174): markdown import converts
  the supported LaTeX subset to native OMML math runs and renders fenced
  mermaid blocks to SVG through the shared `@fusion-office/markdown`
  package; markdown/HTML export writes math and diagrams back so documents
  round-trip. pm consumes the same renderer for live markdown assistant
  replies.

### Fixed
- pdf: a resting mouse cursor over a freshly opened menu no longer steals
  focus from keyboard activation — Enter on a folded phone menu item could
  trigger the item that happened to sit under the cursor instead of the
  focused one (issue #173).

## [0.1.65] - 2026-12-30

### Fixed
- Comparison matrix tables clamp their height inside the safe content area,
  reserving room for the footnote, instead of overflowing past the 6.10in
  boundary on dense decks; the overflow used to trip E_FONT_BELOW_FLOOR every
  patch round and force the pipeline to FAILED_SAFE with
  L4_NO_VALID_ARTIFACT (#171).

## [0.1.64] - 2026-12-30

### Fixed
- Deck architecture flow edges are clipped to node boundaries and routed
  through a shared lane when a straight segment would cross an intermediate
  node, so connectors no longer strike through node text or skip-layer boxes;
  edge labels on lane routes are offset clear of the line (#170).
- Comparison matrix header cells use `text_primary` font color on
  non-highlighted columns instead of `bg` on a light surface fill, meeting
  WCAG contrast in the `academic_clean` theme (#170).

## [0.1.63] - 2026-12-30

### Fixed
- Render memory floor reads `MemAvailable` from `/proc/meminfo` instead of
  `SC_AVPHYS_PAGES` (#168): on Linux `SC_AVPHYS_PAGES` approximates MemFree and
  excludes reclaimable page cache, so healthy hosts (MemAvailable ~2GB) were
  rejected with `E_RENDER_POOL_UNAVAILABLE` and deck renders degraded with
  `L2_RENDER_POOL_BYPASSED`. `MemAvailable` wins, then `MemFree+Buffers+Cached`,
  then the sysconf fallback for non-Linux hosts.
- Deck architecture text fits its render budget and unsupported chart bodies are
  rejected at compile with an explicit diagnostic instead of a silent overflow
  (#164).
- Preview renders materialize their blob artifact so the artifact store keeps
  the rendered output.

### Added
- PPTX layout inventory endpoint for uploaded template masters, powering
  layout-aware deck compilation.
- Shared mobile foundation for the HarmonyOS ArkWeb shell (Phase 1 of #165): a
  service-worker origin guard for the pm app, `npm run harmony:build` staging
  built apps into the HAP rawfile layout, and a resizes-content viewport fix.
- Pdf mobile pass (Phase 2 of #165, #167): 44px touch targets on coarse
  pointers and phone widths, touch double-tap equivalents for the text drag
  handle, measure overlay, form designer, and organize tiles, and a
  transient-retry stamp font fetch that serves the WOFF2 face.
- Repaired committed-but-dead pdf e2e specs: the missing
  `tests/e2e/tokens/colors.js` fixture (imported since #81), ten unresolvable
  token import paths, a browser-context color reference, stale font stubs, and
  a fail-closed model seed in the pdf and pm assistant specs.

## [0.1.62] - 2026-12-27

### Fixed
- Deck AST compile no longer rejects editor output that carries unknown
  fields: the top-level deck body (#159) and, now, `ArchEdge` and
  `ArchitectureFlowBody` all use `extra="ignore"`, so additional edge/flow
  fields compile instead of failing with `extra_forbidden`; `from`/`to`
  alias handling is unaffected. (#158, #159)

## [0.1.61] - 2026-12-20

### Added
- Deck records moved into a SQLite WAL store: `services/office-api`'s
  `workspace/decks.db` is now the single source of truth, with an
  `expected_revision` compare-and-swap inside `BEGIN IMMEDIATE` so concurrent
  workers fail loud with `409 E_REVISION_MISMATCH` instead of losing updates,
  a `FUSION_OFFICE_DECK_REVISION_TTL` (default 10) revision window, and
  content-addressed artifact blobs under `workspace/blobs/<xx>/<sha256>`
  (deduplicated, refcounted, mode 0600). Legacy per-deck `state.json`
  workspaces import on first read and stay readable. (#141)
- OOXML compliance gate for emitted pptx packages: `pptx_validate` lints every
  package (duplicate entries, dangling relationships, `[Content_Types].xml`
  coverage, unsafe names) and validates PresentationML/DrawingML/ChartML
  parts against the ECMA-376 5th edition transitional XSDs via lxml whenever
  the bundle is fetched (`scripts/fetch-ecma376-xsds.py` +
  `FUSION_OFFICE_ECMA376_XSD_DIR`); the new `office-api-compliance` CI job
  runs zip lint + XSD + a real LibreOffice round-trip over 20 deterministic
  golden decks. PowerPoint / Keynote / WPS stay a documented pre-release
  manual gate (`docs/pptx-compliance-manual-gate.md`). (#145)

### Security
- LibreOffice headless preview rendering hardened: the throwaway profile
  seeds `DisableMacrosExecution`, macro/script parts and external
  http(s)/file/ftp relationships are stripped from the input before soffice
  runs with `--norestore --nolockcheck --nofirststartwizard` (inside a Linux
  user+net namespace when `unshare` supports it), each renderer is SIGKILLed
  as a whole process group on timeout with no zombies, and a 1 GiB memory
  floor (`FUSION_OFFICE_API_RENDER_MEMORY_FLOOR_BYTES`) queues renders while
  free memory sits below it. (#144)

## [0.1.60] - 2026-12-20

### Fixed
- `GET /health` now answers the same liveness payload as `/healthz`, matching
  the `/health` convention of the other loopback services (issue #150).
- `services/office-api/start.sh` gained a `check-port` guard: it refuses to
  bind a port registered to another service in `architecture/port-registry.yaml`
  or a port already held by a live process, so a stale manual launch can no
  longer squat on fusion-design's 11493 (issue #152).
- Aligned the Pillow floor with reportlab's requirement: office-api now
  declares `Pillow>=13` and the shared venv runs Pillow 13.0.0, clearing the
  `pip check` conflict (issue #149).

## [0.1.59] - 2026-12-19

### Security
- Bound deck records to tenant and owner identity on creation. All stateful deck
  HTTP routes and MCP tools now verify a server-minted HMAC-signed caller on
  every read, preview, patch, and artifact download. Same-tenant ACL and
  explicit admin override are supported; legacy records without ownership are
  quarantined. Denials emit caller/deck/operation/timestamp audit logs. (#143)
- Startup now requires `FUSION_OFFICE_IDENTITY_HMAC_KEY` with at least 32
  bytes, sourced from the environment or gitignored service `.env.local`.
- Compile, patch and HTTP/MCP preview responses now expose opaque artifact ids
  and five-minute signed HTTP blob URLs, never host filesystem paths.
  `GET /v1/artifacts/{id}` supports signed query or Bearer credentials, exact
  MIME/integrity/revision headers, tenant-bound authorization and no-store
  caching. Verified downloads retry one digest mismatch; tampering answers
  `409 E_ARTIFACT_INTEGRITY`. Compatibility URI aliases remain. (#142)

### Fixed
- Increased LibreOffice preview conversion timeout from 10 to 60 seconds by
  default and added `FUSION_OFFICE_API_RENDER_TIMEOUT_S`; fresh font profiles
  on the production macOS host exceeded the old bound.
- Invalid deck ids no longer create workspace directories before a 404.

## [0.1.57]

### Changed
- Migrated brain-layer prompt kernels (role kernels, execution FSMs, skill packs,
  risk gate, app prompt assembly) to the external `@fusion/prompt-kernels` package
  pinned at v0.1.0. All five apps now import `buildAppPrompt` directly from the
  shared package; local implementations and duplicate tests are deleted. (#139)
- Root test runner defaults to 4 Vitest workers per app lane to prevent CPU
  oversubscription on large suites. `VITEST_MAX_WORKERS` overrides the default.
- On Node 25+, the root test runner propagates `--no-experimental-webstorage`
  so Vitest workers use jsdom `localStorage`.

### Fixed
- Presentation E2E assistant spec now matches the SDK's omission of falsy model
  values in request options.

## [0.1.0]

### Added
- Five local-first browser apps: documents, spreadsheet, presentation, pdf, pm
  (migrated from HeyPuter/everything per README sourcing table).
- Shared `packages/storage`: File System Access API primary, OPFS fallback,
  IndexedDB index.
- Shared `packages/ai-client`: OpenAI-compatible client for fusion-gateway with
  streaming, tools, JSON helpers, and the shared agent loop.
- Fail-closed model policy handling: with no tenant allowlist the model picker
  is hidden and no model may be used (gateway-enforced, client fail-closed).
- `start.sh` lifecycle: registers ports 11485-11489 then serves the five built
  apps, with register-then-start self-check.
