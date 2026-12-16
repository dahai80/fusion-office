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
