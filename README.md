---
doc_id: fusion-office/readme
product: fusion-office
class: app
entry: guided-ui
doc_type: readme
title: { zh: "Fusion Office 总览", en: "Fusion Office" }
audience: end-user
status: draft
version: 0.1.0
updated: 2026-11-07
owner: "@dahai"
source_of_truth:
  - README.md
---

# Fusion Office

Local-first office suite for the Fusion ecosystem. Five browser applications share one
storage layer and one AI client, run entirely on your machine, and mount into the Fusion
union web shell through `fusion-gateway`.

## What is included

| App | Purpose | Source |
| --- | --- | --- |
| `apps/documents` | Word processor with `.docx` open/save, track changes, comments, spellcheck | MIT, migrated from HeyPuter/everything |
| `apps/spreadsheet` | Spreadsheet with formulas, charts, pivot tables, `.xlsx` | AGPL-3.0-only, migrated from HeyPuter/everything |
| `apps/presentation` | Slide editor with `.pptx` support and AI deck generation | MIT, migrated from HeyPuter/everything |
| `apps/pdf` | PDF viewer, annotation, form filling, OCR, AI assistant | MIT, migrated from HeyPuter/everything |
| `apps/pm` | Local project management with tasks, boards, timeline | MIT, migrated from HeyPuter/everything |
| `packages/storage` | Local-first file storage: File System Access API, OPFS fallback, IndexedDB index, optional write-through mirror to the artifacts-engine store of record (`configureRemote`, fail-soft; account-stable session id so files follow the account across browsers, issue #120; `readRemoteFile` rehydrates evicted files; `reconcileRemote` repairs drift and pulls files written elsewhere; `wireShellRemote` wires the shell session, issue #71) | First-party |
| `packages/ai-client` | OpenAI-compatible client for `fusion-gateway` with streaming, tools, JSON helpers, and the shared agent loop | First-party |

Every application runs as a static Vite build. There is no server component, no account
system, and no cloud dependency. Files live in a folder you pick or in the browser's
origin-private file system.

## Architecture

```text
apps/documents  apps/spreadsheet  apps/presentation  apps/pdf  apps/pm
        |                |                |             |         |
        +----------------+----------------+-------------+---------+
                                   |
                         packages/storage   packages/ai-client
                                   |                |
                        FSA / OPFS / IndexedDB     |
                                                   |
                                          fusion-gateway :11432
                                                   |
                                            fusion-mlx :11434
```

- Each app is an independent Vite entry point. Vite uses a relative `base`, so the same
  build works standalone and behind the gateway's `/shell/<id>/` prefix.
- `packages/storage` resolves a writable root once per session: the File System Access
  API directory picker when available, otherwise OPFS. A dismissed picker, or a browser
  that aborts it without a user gesture, falls back to OPFS so the app keeps working. A
  best-effort IndexedDB index tracks path, size, and modification time for listings.
  Reading a folder that does not exist yet yields an empty listing, and stating a path
  under a missing folder yields `null`, so a first boot never logs a not-found error.
- `packages/ai-client` is the only path to a model. It calls an OpenAI-compatible
  `/v1/chat/completions` endpoint, defaults to `http://127.0.0.1:11432`, and never
  embeds model logic. It is an installable package (issue #65): published to npm as
  `@fusion-office/ai-client`, gateway contract documented in
  `packages/ai-client/README.md`; downstream packages extend the shell-served port
  set via `VITE_FUSION_SHELL_PORTS`. `createAgent` in the same package runs the tool
  loop shared by the documents, PDF, and project assistants. Role kernels,
  execution FSMs, skill packs, app prompt assembly, and the L0/L1/L2 risk gate
  live in the separate
  [`@fusion/prompt-kernels`](https://github.com/dahai80/fusion-prompt-kernels)
  repository (issue #139); all five apps and `createAgent` consume its pinned
  `v0.1.0` tag. No brain-layer prompt module is kept or re-exported by
  `packages/ai-client`. When a tool-bearing
  stream ends with no tool calls despite the model spending tokens (some
  Anthropic-protocol relays drop the tool-call deltas), `chatStreamEvents` retries
  the request once without streaming and recovers the tool calls.
- AI traffic is gated by the gateway API key. Browser builds read the key at build time
  from `VITE_FUSION_GATEWAY_KEY`. PDF and project AI surfaces check `isConfigured()` and
  explain what is missing before sending anything; the other apps surface the gateway's
  error in their own UI.

## Requirements

- Node.js 22.18 or newer and npm 10 or newer.
- A modern Chromium-based browser for the File System Access API. Safari and Firefox
  fall back to OPFS.
- Optional: `fusion-gateway` on `127.0.0.1:11432` with a loaded chat model, for AI
  features.

## Quick start

```bash
npm install
npm run build
npm run dev:documents
```

Swap `dev:documents` for `dev:spreadsheet`, `dev:presentation`, `dev:pdf`, or `dev:pm`.
Each dev server prints its own URL. Data stays in the browser profile used to open it.

To place a production build behind the union shell, see [Union shell integration](#union-shell-integration).

## AI through fusion-gateway

AI calls use the shared `@fusion-office/ai-client` package. Configure it with environment
variables before starting a dev server or build:

| Variable | Default | Meaning |
| --- | --- | --- |
| `VITE_FUSION_GATEWAY_URL` | `http://127.0.0.1:11432` | Gateway base URL |
| `VITE_FUSION_GATEWAY_KEY` | empty | API key sent as `Authorization: Bearer` |
| `VITE_FUSION_MODEL` | `mlx-community/Qwen3.8-27B-8bit` | Default chat model |
| `VITE_FUSION_CUSTOMER_MODE` | unset | Set to `1` to hide the per-app model picker (issue #29) |

Copy `.env.example` to `.env.local` in the app directory (or export the variables in the
shell) and put a gateway API key in `VITE_FUSION_GATEWAY_KEY`. Keys are compiled into the
browser bundle, so use a scoped key, never the master key, and never commit `.env.local`.
`npm run build` refuses to run when `VITE_FUSION_GATEWAY_KEY` equals `FUSION_ADMIN_KEY`
(issue #23): the admin key is unlimited (`rpm: 0` / `tpm: 0` on the gateway's key plane),
so a baked admin key hands the master credential to anyone who downloads the bundle.
Inside the union shell no baked key is needed at all — calls ride the session-gated
`/api/v1/shell/chat/completions` with per-user quota and model policy.

During `npm run dev`, `@fusion-office/ai-client` talks to `/__fusion_gateway` on the app's
own origin, and each Vite config proxies that prefix to the gateway
(`dev/gateway-proxy.mjs`). The gateway's CORS allowlist does not include arbitrary dev
ports, so a direct cross-origin call would fail the preflight and surface as
`Failed to fetch`. Production builds still call `VITE_FUSION_GATEWAY_URL` directly.

### Assistant panel look

The five assistant panels (documents, spreadsheet, presentation, pdf, pm) follow the
agent-panel prototype in `office-research/prototypes/02-agent-panel.html` and
`03-spreadsheet-agent.html`: the user's message sits on the left in a quiet gray
bubble, the reply in a tinted one, every tool call renders as its own card with the
call's detail line, and a change that needs approval shows as an amber confirmation
card with the action spelled out before Allow/Skip. Colors follow each app's theme,
including dark mode. The documents pane filters the visible step list (issue #55):
zero-effect edits (empty `insert_text`) are hidden, and back-to-back identical reads
collapse into one entry with a ×N count badge — the full transcript stays in the
console and the agent's step log; it is a presentation-layer filter only.

### Choosing a model

Each assistant panel shows a model picker that lists the models the gateway offers
(`GET /v1/models`, loaded models first). Picking one stores it per app and every call
that does not name a model uses it; the choice survives a reload. Inside the union
shell, an app without its own pick follows the shell's model preference
(`fusion.shell.model` handoff, read at call time — changing it in the shell applies
without a rebuild). Which models appear — and which each API key may use — is decided
on the gateway side (`allowed_models` per key, backend routing in `fusion-gateway`),
not in this repository. Without a gateway key the picker is absent and
`VITE_FUSION_MODEL` applies. When an app is served by `shell-serve` on its fixed port
(11485-11489), AI calls relay through the server's same-origin `/__fusion_gateway`
route, so the gateway's CORS allowlist never blocks the browser. Inside the union
shell, an app with no pick of its own also asks the gateway for the platform
model-policy resolution (`GET /api/v1/shell/model-policy` under the shell session:
module override > user preference > tenant default, plus the effective allowlist and
privacy mode; cached 5 minutes on success and 60 seconds on failure, so a
tenant-default change applies within minutes without a rebuild). The policy plane
is fail-closed inside the shell, mirroring the gateway's tenant gate: a policy that
cannot be read, or one without a non-empty allowlist, offers no model at all — the
picker empties and hides and no model is sent. Standalone/dev has no policy plane
and keeps the build-time default. A non-empty allowlist also drops the fallback
entry and any stored choice outside the list, and with exactly one selectable model
the dropdown hides entirely; the gateway enforces the same tenant policy on chat
requests, so the picker alone is not the gate. Setting `VITE_FUSION_CUSTOMER_MODE=1`
at build time removes the picker from every panel entirely (issue #29): model choice
is an administrator concern, and the resolution chain — explicit call, stored pick,
shell preference, policy, build default — is unchanged. When the resolution chain
has no model to send (a fail-closed policy with an empty allowlist, or no default),
the request fails before it leaves the browser with a message telling the customer
to ask their administrator (issue #28) instead of a `model: ""` rejection from the
gateway. Allowlisted models that the
gateway's `/models` catalog does not list (a local MLX model under a cloud
catalog, for example) still pin the picker as unloaded options, and the send
path clamps a stored choice or build default from before the policy landed to
the policy-resolved model instead of shipping a guaranteed 403. Inside the shell no gateway key is
needed at all: AI
calls go to the session-gated `/api/v1/shell/*` endpoints and authenticate with the
HttpOnly shell-session cookie, so nothing extractable is baked into the bundle and
usage is attributed per user (quotas and model policy apply). The static-key `/v1/*`
path remains only for standalone dev outside the shell, and its use is logged as a
warning.

AI surfaces by app:

- Documents: an assistant pane that works the open document through tools: read it, find
  text, insert or replace text, format a selection, insert a table or a page break, and
  add a link. Replacing the selection asks before it runs, and every change is a single
  undo step. Grammar checks, translation, smart lookup, and image prompts remain. The
  thesaurus pane asks the model for senses and synonyms (the static WordNet list stays
  as the offline fallback), the alt-text pane can suggest a description from the image
  context, and Tools → Summarize with AI opens a summary pane with a one-click
  insert-at-top (20,000-character input cap).
- Spreadsheet: formula generation and explanation, data questions, translation, and
  sheet functions such as `AI` and `TRANSLATE`. The error smart tag can ask the model
  to explain a failing formula (`#DIV/0!` and friends, with sampled cells), and the
  chart dialog can propose a chart type, orientation, and title from a sample of the
  selected range before you confirm the insert. The assistant also has a
  cross-session memory tool (`grep_rollouts`, issue #45/#47): when the local
  office-api service is reachable, it searches the outcomes past sessions reported
  ("like last week's deck", "what was rejected before"); otherwise it says the memory
  is unavailable and answers from the workbook.
- Presentation: prompt-to-deck generation, assistant panel, and slide review. The
  speaker-notes pane has Generate-with-AI buttons for the current slide and for all
  slides (batched with an 8,000-character payload cap, written through the same
  edit/undo path as the notes box).
- PDF: the **Ask AI** sidebar tab is an assistant over the open file. It reads pages and
  finds text through tools, moves to a page, changes the zoom, and adds a bookmark (the
  one change, undoable). Two quick actions round it out: **Summarize document** (bounded
  read through the same page caps, structured summary with page references) and
  **Translate page** (remembers the last target language). Scanned documents need OCR first.
- Projects: a project assistant in the board header reads the project and changes it:
  create, update, move, archive and delete tasks, add checklist items and comments, and
  add columns. Deleting a task asks before it runs. **Break down with AI** on a task
  still turns it into a checklist through a JSON reply. The brief panel can generate an
  **AI standup** (done recently, due today, overdue and near-due risks) from the project
  state, and quick add parses a typed line with the model when configured — title,
  column, and due date — falling back to the mechanical parse otherwise.

The three agentic surfaces share the loop in `packages/ai-client/src/agent.js`: it sends
the conversation with the tool schemas, runs the calls the model asks for, feeds the
results back, and stops after a bounded number of rounds. Each app owns its tools, which
describe themselves for the step list and declare which calls change the file.

### Long-context discipline

All assistants follow the same four rules so long sessions stay fast and cheap on the
local model:

1. The document never travels whole. The first user message carries a short snapshot
   summary (counts, outline, selection); the assistant reads regions on demand through
   capped tools (`read_document` ranges, spreadsheet `read_range`, PDF `read_pages`,
   `list_tasks`, presentation `read_slide`).
2. The system prompt is always the first message, and the leading part of the
   conversation stays stable so the model's prompt prefix cache keeps hitting.
3. Every read tool caps what it returns and, when it must cut, says what it cut and how
   to continue (for example, the 20,000-character selection cap, the 14,000-character
   PDF page cap, the 300-task list cap, and the 100-slide listing cap).
4. Old tool results and evicted turns are replaced by a rolling change log. Each change
   a tool reports becomes one line (`- Set the cell (Sheet1!B2)`), kept newest-bounded
   to 100 entries and injected right behind the system prompt, so the assistant remembers
   what it did without replaying raw history.

### Outcome signals (issue #33)

Every confirmed or failed assistant action is reported to the training-data plane.
`createOutcomeReporter` (`packages/ai-client/src/outcomes.js`) posts one record per
outcome in the rollout-tap schema v1 shape to office-api's `POST /v1/outcomes`, which
appends it to a JSONL sink fusion-trainer's `rollout_ingest` reads unchanged. Signals
and default rewards match the trainer's map: `task_success`/`user_accepted` = 1.0,
`user_edited` = 0.5, `user_rejected`/`error` = 0. The shared agent loop reports
`user_accepted`/`user_rejected` on approvals and `task_success`/`error` at turn end;
spreadsheet's plan-apply core reports the same, documents reports `user_edited` when
the user undoes a turn's changes. Every agent turn mints one rollout id and sends it
as the `X-Fusion-Rollout-Id` header on each chat request, so the gateway's rollout
tap and these outcomes can be correlated per turn. Reporting is fire-and-forget
(idempotent per rollout event, failures only logged) and never blocks the user action.
Message content is redacted to `[redacted:N]` unless the reporter is built with
`contentMode: "raw"`.

Verify end-to-end connectivity with a real loaded model:

```bash
FUSION_GATEWAY_KEY=<scoped-key> node scripts/verify-ai.mjs
```

The script checks model registration, plain chat, streaming chat, tool-event streaming,
the PDF and project JSON paths, and the real adapter paths in documents, spreadsheet,
presentation, and the PDF assistant panel. It uses jsdom only to load those browser
modules and exits non-zero if any step fails.

## Union shell integration

Each app ships `web/manifest.json` and registers with `fusion-gateway` at
`POST /api/v1/shell/manifests`. The gateway proxies `/shell/<id>/` to the app's upstream
static server and requires a shell session token, not an API key.

The five manifests share `"group": "fusion-office"` with `group_title` `Fusion Office`,
so the union shell renders one top-level menu with Documents, Spreadsheet, Presentation,
PDF, and Projects beneath it in `sort` order 1 to 5. Module ids, paths, and entries stay
unchanged wire contracts. The grouped menu appears in shells that support manifest schema
v2 (`group`); older shells still list the modules flat.

`scripts/shell-serve.cjs` starts a static server per built app on fixed ports
11485-11489 (registered in `architecture/port-registry.yaml`), registers all five
manifests, heartbeats them, and unregisters on exit. `start.sh` wraps it with the
fusion-supervisor lifecycle contract and resolves the admin key from the
environment, `.env.local`, or the gateway config:

```bash
./start.sh start | stop | restart | status | log
```

Before serving, `start` verifies its `fusion-office` entry exists in
`architecture/port-registry.yaml` (register-then-start self-check) and refuses an
unregistered port. `FUSION_REGISTRY` points at another registry copy,
`FUSION_SKIP_REGISTRY_CHECK=1` bypasses the check, and a missing registry file only
warns (standalone deployments).

Run directly (same fixed ports):

```bash
FUSION_ADMIN_KEY=<admin-key> node scripts/shell-serve.cjs
```

With fusion-supervisor running, `fusion-sv up fusion-office` starts and supervises
it: crash auto-restart, health history, and the web console. `fusion-sv down
fusion-office` stops it.

For a one-shot route check, add `--smoke` and provide the master key used to derive the
shell session secret:

```bash
FUSION_ADMIN_KEY=<admin-key> \
FUSION_GATEWAY_MASTER_KEY=<master-key> \
node scripts/shell-serve.cjs --smoke
```

The smoke run registers each module, requests `/shell/fusion-office-<app>/` with a minted
short-lived session, verifies the HTML app root and one hashed asset, then unregisters
everything and exits. Both keys stay in environment variables and are never written to
the repository.

### Standalone executable

The suite also ships as a single self-contained executable per platform
(linux-x64, win-x64, darwin-arm64, darwin-x64). `scripts/build-sea.mjs` turns the
five built apps and their manifests into Node single-executable-application
assets; `scripts/shell-serve.cjs` reads them from inside the binary, so nothing
but the executable is needed to serve all five apps on the fixed ports.

```bash
npm run build            # the five apps must be built first
npm run sea:build        # requires Node >= 26.7; writes dist-sea/fusion-office
FUSION_ADMIN_KEY=<key> ./dist-sea/fusion-office
```

If the union shell gateway is unreachable, the executable still serves every app
on 11485-11489 and logs that it started without shell registration. Pushing a
`v*` tag runs `.github/workflows/release.yml`, which builds all four platform
executables and attaches them to the GitHub release. The gateway relay and
AI calls still require a reachable `FUSION_GATEWAY_URL` (default
`http://127.0.0.1:11432`).

### Deep-link hand-off from other Fusion modules

Another Fusion module (fusion-design is the first caller) opens a generated document or
deck through the app's own URL. The payload rides in the URL fragment, so nothing is sent
to any server and the apps stay static; the hand-off applies when the app opens, and
saving keeps following the app's normal flow (the workspace picker, then the file).

Documents — open a new document with content already in it (issue #6):

```text
#/new?title=<name>&body=<urlencoded content>&format=html|markdown|text&source=<module>
```

- `format` defaults to `markdown`; `md`, `txt`, and `plain` are accepted aliases.
- `name` is a synonym for `title`. `source` is recorded in the browser log only.
- The content takes the same import path as a dropped Markdown, HTML, or text file.
  Up to 1,000,000 characters; a larger body is refused with an actionable message.
  Bigger artifacts should travel as files.
- A `#/new/<template>` template alongside a `body` is ignored.

Presentation — open the library with the describe-your-presentation box prefilled:

```text
#/home?prompt=<urlencoded>&source=<module>
```

The prompt is prepared, not run: writing the deck stays a user action, because it spends
model calls. The prompt is capped at the box's 4,000 characters.

Both apps ignore deep links whose parameters are absent, and unknown parameters never
change behavior.

## Asset weight (issue #12)

The bundled fonts ship as WOFF2. The TTF originals stay in `apps/<app>/public/fonts/`
for the font-metrics tests and the SHA-256 provenance in `PROVENANCE.md`; the Vite
build strips them from `dist` (`dev/strip-ttf-dist.mjs`), so runtime loads only the
`.woff2` conversions produced by `scripts/convert-fonts.py` (fontTools, lossless —
no glyph subsetting, metric tables unchanged). `npm run build` also emits a `.gz`
sibling for every compressible `dist` file over 1 KB (`scripts/gzip-dist.mjs`), and
`scripts/shell-serve.cjs` serves the `.gz` sibling when the client accepts gzip, so
a narrow pipe pays the compressed byte cost without per-request compression work.
Heavy on-demand assets (`fixtures/`, `thesaurus/`, `dictionaries/`, `ocr/`) are
fetched only when their feature is used, never on first open.

## Build and test

```bash
npm run build            # build all five apps sequentially
npm test                 # run all five vitest suites sequentially
npm run build -w apps/pdf
npm test -w apps/pdf
npm test -w apps/pdf -- tests/ai-panel.test.js
```

The root test runner limits each Vitest lane to four workers by default to avoid
CPU oversubscription on large local suites. Set `VITEST_MAX_WORKERS` to override
that default. On Node 25 and newer it also propagates
`--no-experimental-webstorage` so Vitest workers use jsdom `localStorage`.

`npm install` runs `patch-package` for the presentation app and links shared test
dependencies. Browser end-to-end suites exist in all five apps and require Playwright
browsers:

```bash
npx playwright install
npm run test:browser -w apps/documents
npm run test:browser -w apps/spreadsheet
npm run test:e2e -w apps/presentation
npm run test:e2e -w apps/pdf
npm run test:browser -w apps/pm
```

Documents, spreadsheet, and pm use `PLAYWRIGHT_PORT` (defaults 5189, 5190, 5191) and
launch the installed Chrome unless `PLAYWRIGHT_CHANNEL=chromium` selects Playwright's
bundled build.

Each app has an `assistant-tools` browser spec that drives every AI assistant tool
through the real UI. The specs answer the model's requests from a mocked gateway in the
page, so they need no API key, gateway, or loaded model. Documents uses its dev mock;
the other apps route the gateway's completion endpoint to a scripted event stream.

The document-capability service has its own Python suite:

```bash
cd services/office-api
python -m pytest tests -q
./start.sh start          # 127.0.0.1:11492
./start.sh stop
```

## HarmonyOS app

`harmony/` holds a native HAP (issue #165 Phase 3): a home page listing the
five apps, each opened in one ArkWeb `Web` component fed by a loopback HTTP
server bound to `127.0.0.1` (ports 18480-18489) that serves the staged app
dists from rawfile — no cloud, no external network access.

```bash
npm run harmony:build    # stage the five dists into harmony rawfile
cd harmony
DEVECO_SDK_HOME=/Applications/DevEco-Studio.app/Contents/sdk \
  /Applications/DevEco-Studio.app/Contents/tools/hvigor/bin/hvigorw \
  assembleHap --mode module -p product=default --no-daemon
./sign_hap.sh            # sign outside hvigor with local debug material
```

Signing runs outside hvigor because this hvigor version only accepts
DevEco-encrypted password ciphertext in `signingConfigs`; see
`harmony/README.md` for the full build/sign/install flow and material
layout.

## Document-capability service

`services/office-api` is a small FastAPI service that exposes file operations to
other Fusion projects (first consumer: `dahai80/envipermit`). It implements the
contract in issue #1:

- `POST /v1/xlsx/parse` — multipart `file`; returns sheets, tables, flattened merged
  cells, and `unparsed_regions` for blocks whose header cannot be inferred.
  Large-sheet pattern (issue #45): with `mode=sketch` the response carries structure
  only (per-sheet dimensions plus each block's absolute range, size, and headers —
  no cell data); with `sheet` + `region` (e.g. `B3:F200`) it parses one localized
  region, capped at 200,000 cells with an actionable `422` over cap, and answers
  absolute range names so the two stages join. The high-level action surface stays
  intact — no decomposition into primitive cell operations.
- `POST /v1/docx/fill` — multipart `file` plus a `values` JSON object; fills
  `{{placeholder}}` markers in paragraphs, table cells, headers and footers and returns
  the filled binary with `X-Office-Doc-SHA256` and `X-Office-Unfilled`.
- `POST /v1/pptx/parse` — multipart `file`; returns slides as structured JSON
  (`index`, `title`, reading-order `body` lines, speaker `notes`), matching the
  content fusion-rag extracts (issue #32).
- `POST /v1/pptx/write` — optional multipart `file` plus a `slides` JSON array;
  each entry `{index?, title?, body?, notes?}` modifies slide `index` in place or
  appends a new slide, and the updated deck comes back as binary with
  `X-Office-Doc-SHA256`. Slide masters and layouts are preserved. With
  `format=markdown` the `slides` field carries markdown instead and a fresh deck
  is generated: headings start slides, paragraphs fill the body, pipe tables
  render as pptx tables — the same write-back contract fusion-artifacts-engine
  uses in-process (issue #36).
- `POST /v1/docx/parse` — multipart `file`; returns the document as ordered
  blocks (`heading` with level, `para`, `table` rows) for import into an editor
  (issue #35).
- `POST /v1/docx/write` — a `markdown` form field; returns the .docx binary with
  `X-Office-Doc-SHA256`, headings/paragraphs/tables mapped from the markdown
  blocks, round-tripping with `/v1/docx/parse` (issue #35).
- Fidelity gate (issue #65): write/fill roundtrips are anchor-checked against
  the office-bench fidelity semantics (fusion-bench#67/#68) — every pinned
  anchor string survives and styled runs plus out-of-scope content stay intact
  (`tests/test_markdown.py`, `tests/test_docx.py`). The live office-bench
  regression gate (baseline 71.9%) needs the local engine on
  `127.0.0.1:11432`, so it runs pre-release via
  `fusion-bench office-bench` from the fusion-bench checkout, not in CI.
- Golden corpus gate (issue #66 Leg 2): 120 real-world OOXML files
  (`fixtures/office-corpus/`, Apache-2.0 test data from apache/poi and
  plutext/docx4j, prefixed `poi-`/`docx4j-`, hash-pinned in `SHA256SUMS`,
  LFS-backed) must every one parse without error and parse deterministically
  (`tests/test_golden_corpus.py`). Password-protected legacy OLE workbooks are
  excluded at build time — they are not OOXML packages. `parse_deck` also
  reads `.ppsx` slideshow packages, a gap the corpus caught. Rebuild the
  corpus with `python scripts/build-office-corpus.py <poi-checkout>
  <docx4j-checkout>`; sources and licenses are listed in the corpus
  `SOURCES.md`. The LibreOffice re-serialize oracle stays deferred until the
  gate can run somewhere with the engine.
- `POST /v1/outcomes` — app-reported outcome records (rollout-tap schema v1:
  `rollout_id`, `model`, `messages`, `outcome.signal`), appended to the sink
  JSONL that fusion-trainer's `rollout_ingest` consumes (issue #33).
  `schema_version` 2 records (#48, fusion-trainer#111) add two optional
  fields: `env_state` (an object with the file paths/hashes and working dir
  needed to replay or reset the task environment) and `validator` (a
  versioned OOXML-level checker: `{name, version, status}` with status
  `untested`/`passing`/`failing` — the trainer's validator audit gate reads
  it). Records on either version may carry an optional `outcome.task_id`
  (#59, fusion-trainer#116/#117) — the registry id of the office task the run
  belongs to; the trainer's `from-rollouts` groups paired co-rollouts by it.
  Version 1 records stay valid; both versions append unchanged.
- `GET /v1/rollouts/grep?q=<regex>&limit=<1-100>` — grep-style retrieval over the
  same sink file: regex over JSONL lines, matches returned as parsed records (or
  `record: null` for unparseable lines) with line numbers and a `truncated` flag;
  the sink path and an `exists` flag ride along. No new storage (issue #45).
- `GET /v1/graph` — the entity-tool graph over the endpoint registry (#50,
  fusion-trainer#111 CrossEnv): nodes are the endpoints with the artifact types
  they consume and produce, edges join producers to consumers (deterministic,
  re-runnable — no LLM in the loop) and carry the curriculum stage; the trainer
  synthesizes cross-app tasks on the edges.
- Section ingest (W1, #90): `POST /v1/ingest/extract-sections` takes a
  docx/xlsx/pptx upload and answers section-addressed content — heading
  hierarchy with deterministic `section_id` (`sec_` + sha256 of the heading
  path and ordinal), the full markdown, and `doc_sha256`. Files over 50 MB
  must pass `stream=true` (NDJSON, one section per line, a `done` summary
  last); the hard cap is 2 GB.
- xlsx write-back (W2, #90): `POST /v1/xlsx/write` turns markdown into a
  workbook — headings become worksheets, pipe tables become rows with numeric
  coercion — symmetric with the docx/pptx write legs.
- PDF and MS-Project write-back (issue #103): `POST /v1/pdf/write` renders
  the same markdown contract (headings, paragraphs, pipe tables) into a real
  PDF through reportlab, CJK riding on the built-in `STSong-Light` CID font
  (no TTF assets to ship); `POST /v1/mppx/write` turns a task pipe table
  into MS-Project XML interchange (MSPDI) that Project/LibreOffice/Gantt
  tools import — the closed `.mpp` binary stays honestly out of scope. Both
  carry `X-Office-Doc-SHA256`, the write-through mirror, and `artifact_mode`.
- Deterministic reward scorer (issue #91): `POST /v1/rewards/check` grades an
  xlsx candidate against a JSON rule list (`{id, args}`) — 28 `excel_answer_*`
  value rules and 10 `excel_cell_formula_*` formula rules (rule ids follow the
  OfficeRL naming, arXiv 2612.13448, Apache-2.0; semantics implemented from
  the fusion-bench task families). Pass/fail only; integrity gates the group
  (unopenable = 0.0); `unsupported_rule`/`runtime_error` fail loud, never
  silently pass. One scorer shared by fusion-bench (eval) and fusion-trainer
  (GRPO reward) removes the drift risk between measuring and training.
- Office-file text extraction (issue #93): `POST /v1/extract` turns a
  pptx/docx/xlsx upload into `{name, chars, truncated, outline, text, pages}`
  for chat-context reads — the capability fusion-site's attachment route used
  to parse locally with JSZip; the site now proxies this endpoint. pptx
  answers `## Slide N` sections with a per-slide outline line, docx answers
  paragraph text, xlsx reads shared strings (v1). `pages[]` holds 4,000-char
  chunks partitioning `text` for paged reads. Honest errors: `415` unsupported
  format, `422` malformed/empty, `413` over the 10 MB cap, `truncated` at 50k
  chars.
- Template-based pptx build (issue #95): `POST /v1/pptx/build` takes an
  uploaded master (`template`, optional — when omitted the bundled
  Fusion-Master-PPTX is the default style source, 16:9 with the Fusion
  tokens) plus a slide plan
  (`slides[]` = `{layout?, title, body[], notes?}`) and returns the assembled
  binary — slides append in order on the named template layout (exact then
  case-insensitive name match; unknown names fall back to the default
  layout with a WARNING), placeholders fill natively through python-pptx,
  and the template's masters/layouts ride along untouched. The live
  acceptance shape: upload a house-style master, chat drafts the pages, the
  finalize turn posts the page list and gets a real .pptx back on that
  master.
- Bundled reference masters: `GET /v1/templates` lists the Fusion master files in
  `templates/` at the repo root (`Fusion-Master-{PPTX,DOCX,XLSX,PDF}` plus
  `fusion-tokens.json` — name, kind, MIME, size, sha256), and
  `GET /v1/templates/{name}` serves the bytes (name-matched against an allowlist, so
  no path traversal). Consumers fetch a master here and post it back to
  `/v1/pptx/build` — or skip the upload entirely and let the build default to
  the bundled Fusion-Master-PPTX. The directory
  defaults to `templates/` in the repo checkout and can be moved with
  `FUSION_OFFICE_TEMPLATES_DIR`; a deployment without the masters fails loud with a
  `404` and the env var name. `tests/test_master_templates.py` pins that the bundled
  masters parse cleanly and build decks on them.
- Canonical wire contracts: `GET /v1/contracts/{name}` serves the byte-identical JSON
  Schema packaged by `fusion-contracts` for a name in its manifest; unlisted names
  return `404`. These cross-repository wire schemas do not replace the stricter
  office-local DeckAST compiler schema at `/v1/decks/schema`.
- Deck compiler (intelligent-office spec, architecture/intelligent-office-20260-1214.md):
  the service also exposes the deterministic document-engine contract under
  `/v1/decks/*` for agent callers (cowork / agent-studio). Upstream agents declare
  a DeckAST (9 semantic layout kinds, no coordinates) and the compiler owns all
  geometry: `GET /v1/decks/schema` self-describes themes, char budgets, the JSON
  schema and diagnostic codes; `POST /v1/decks/compile` validates, lints
  (E_TABLE_DIM_EXCEEDED, W_CHAR_BUDGET_OVERFLOW, W_CONSECUTIVE_LAYOUT,
  W_MISSING_CITATION, ...), renders native python-pptx primitives (tables,
  charts, shape connectors) and persists a deck store with revision artifacts;
  `PATCH /v1/decks/{id}/slides` patches with exactly 4 ops (replace_slide,
  delete_slide, insert_after, reorder_slides; envelope maxItems 10) and
  optimistic locking (`409 E_REVISION_MISMATCH`); `GET /v1/decks/{id}/manifest`
  and `GET /v1/decks/{id}/artifact` read state and bytes;
  `POST /v1/decks/{id}/preview` renders PNG proofs via LibreOffice headless
  (async pool: 2 concurrent conversions, 60 s default cap configurable with
  `FUSION_OFFICE_API_RENDER_TIMEOUT_S`, throwaway profile per call;
  dpi whitelist 96/150/200; per-page content-hash cache with `cache_hits`;
  per-slide visual telemetry: whitespace_ratio, margin_violation,
  estimated_overlap_pairs, min_rendered_font_pt; issue #144 hardening:
  macro execution disabled in the profile, macro/script parts and external
  http(s)/file relationships stripped from the input zip, `--norestore
  --nolockcheck --nofirststartwizard`, Linux user+net namespace via
  `unshare` when available, process-group SIGKILL on timeout with no
  zombies, and a 1 GiB memory floor
  `FUSION_OFFICE_API_RENDER_MEMORY_FLOOR_BYTES` that queues renders while
  free memory sits below it) and answers
  `503 E_RENDER_POOL_UNAVAILABLE` on hosts without soffice. The same
  capability is exposed as 5 MCP tools (`office_get_deck_schema`,
  `office_compile_deck`, `office_render_preview`, `office_patch_slide`,
  `office_get_manifest`; job_id first param) on the FastMCP server mounted at
  `/mcp`. The store lives under `FUSION_OFFICE_API_DECKS_DIR` (default
  `data/decks` in the deploy root); issue #141 moves deck records into a
  SQLite WAL store (`decks.db`, the single source of truth with
  `expected_revision` compare-and-swap so concurrent workers get
  `409 E_REVISION_MISMATCH` instead of losing updates), keeps the last
  `FUSION_OFFICE_DECK_REVISION_TTL` (default `10`) revision descriptors per
  deck, and stores artifact bytes content-addressed under `blobs/<xx>/<sha256>`
  (deduplicated, refcounted, mode 0600); pre-existing per-deck `state.json`
  workspaces import on first read and stay readable.
  Issue #145 adds the OOXML compliance gate: `pptx_validate` lints every
  emitted `.pptx` package (duplicate entries, dangling relationships,
  `[Content_Types].xml` coverage, unsafe names) and, when the ECMA-376 5th
  edition XSD bundle is fetched (`scripts/fetch-ecma376-xsds.py`,
  `FUSION_OFFICE_ECMA376_XSD_DIR`), validates each
  PresentationML/DrawingML/ChartML part via lxml; CI
  (`office-api-compliance`) runs zip lint + XSD + a LibreOffice
  round-trip over 20 deterministic golden decks, and PowerPoint / Keynote /
  WPS stay a documented manual gate (`docs/pptx-compliance-manual-gate.md`).
  Issue #143 binds each record to `tenant_id`, `owner_id`, `created_at`, and
  `acl`. Every stateful HTTP/MCP operation requires the server-minted signed
  `X-Fusion-Caller` header (`tenant_id`, `owner_id`, `role`, `exp`); owner/ACL
  access is same-tenant, with explicit admin override and legacy-record
  quarantine. Missing/invalid identity returns `401`, cross-tenant access `403`
  with caller/deck/op/timestamp audit logs. `start.sh` requires a random
  `FUSION_OFFICE_IDENTITY_HMAC_KEY` of at least 32 bytes from the environment
  or gitignored `services/office-api/.env.local`; never expose it to browsers.
  Upstream site stamping is tracked in dahai80/fusion-site#258.
  Issue #142 adds opaque `pptx_artifact_id`/`png_artifact_id` descriptors and
  five-minute signed `pptx_url`/`png_url` fields to compile/patch and HTTP/MCP
  previews, with digests and sizes; `pptx_uri`/`image_uri` stay as aliases.
  `GET /v1/artifacts/{id}` accepts signed query or Bearer credentials and returns
  the exact MIME, `Content-SHA256`, deck/revision headers and
  `Cache-Control: private, no-store`; verified downloads retry one digest
  mismatch then fail with `ArtifactIntegrityError`. Host paths are never
  exposed. Upstream fusion-site VisualQA migration remains required.
- Write-through mirror (W3, #90): markdown-mode writes push the markdown
  source into the artifacts-engine store (idempotency key `{fmt}:{sha256}`),
  stamp `X-Office-Artifact-Id` on the response, and degrade to a WARNING when
  the engine is unreachable — the write itself never fails on mirror errors.
- `GET /healthz` (alias `GET /health`, issue #150), `GET /readyz`.
- Plan-consistency selection (issue #57, SheetAlign arXiv 2611.26069): the documents,
  spreadsheet, and pdf agent loops re-sample a write-class round 2 extra times at
  temperature 0.7 and compare the proposed tool plans (key-order- and
  order-insensitive signatures; scalar strings are canonicalized first — `42`
  vs `"42"` and `=A1*2` vs `A1*2` are benign drift, not disagreement, #61).
  Agreement or disagreement is emitted as a
  `selection` event, logged on disagreement, and folded into the turn's
  `task_success`/`error` outcome detail so the tap jsonl records `consistency
  k=3 samples=N agreement=<bool>`; the greedy plan always executes (no
  workspace sandbox exists yet, so candidates are compared, never run), and
  read-only rounds keep single-sample latency. Panel tests run with the
  sampler off (same `MODE === 'test'` gate as the puter stub).
- Artifact envelope (issue #53): every document endpoint takes an optional
  `artifact_mode` form field. The default responses stay byte- or content-shaped as
  above. With `artifact_mode=index+preview`, write endpoints answer JSON instead of
  binary — `{"ok": true, "artifact": {"kind", "name", "size", "sha256", "preview":
  {"type": "text", "content"}}}` with the first 500 normalized characters of a
  reparse — and parse endpoints keep their content and add the same `artifact` block
  describing the source upload. Any other value is ignored (raw behavior). Consumers:
  fusion-link maps `response.artifact` to task-outcome `artifact_refs`, fusion-ops
  uplinks it, and the fusion-site console renders the artifact library from it.
- Uploads over 100 MB return `413`; malformed input returns `422`. The service binds to
  loopback only and makes no outbound calls. `/v1/docx/snapshot` is deferred to v0.2.

See `services/office-api/README.md`.

## Project layout

```text
apps/<app>/src        application code
apps/<app>/tests      vitest suites
apps/<app>/web        shell manifest
apps/<app>/dist       production build output (ignored)
packages/ai-client    gateway client
packages/storage      local-first storage
scripts/              build, test, AI verification, shell serving
dev/                  local development helpers and verification logs
```

## Configuration

| File | Purpose |
| --- | --- |
| `.env.example` | Template for gateway URL, key, and model |
| `.env.local` | Local overrides, ignored by git |
| `apps/<app>/web/manifest.json` | Module identity used by the union shell |

Applications have no runtime configuration endpoint. Values are read from `import.meta.env`
at build time and from the browser environment at runtime.

## Storage model

- The first write prompts for a workspace directory through the File System Access API.
  The handle is remembered for the session.
- When the directory picker is unavailable, dismissed by the user, or aborted by the
  browser without a user gesture, storage falls back to OPFS under the page origin.
- File contents are real `.docx`, `.xlsx`, `.pptx`, `.pdf`, JSON, and image files. Nothing
  is stored in a proprietary database.
- An IndexedDB store keeps a best-effort path/size/time index for listings. Loss of the
  index does not lose files.
- Tests use a stub `globalThis.puter` object only when `import.meta.env.MODE === 'test'`.
  Production builds never touch that global.

## Licenses and provenance

- `packages/storage`, `packages/ai-client`, `services/office-api`, and the root tooling:
  Apache-2.0, first-party. See `LICENSE`.
- `apps/documents`, `apps/presentation`, `apps/pdf`, and `apps/pm`: MIT, migrated from
  [HeyPuter/everything](https://github.com/HeyPuter/everything). See the `LICENSE` file
  in each app directory.
- `apps/spreadsheet`: AGPL-3.0-only, migrated from HeyPuter/everything. See
  `apps/spreadsheet/LICENSE`. The root Apache license does not cover this app.
  Distributing a combined binary or hosted service that includes it triggers AGPL
  obligations for that app.

Upstream fixes belong upstream; report them to HeyPuter/everything instead of patching a
divergent copy here.

## Status

Milestones M0 through M5 of the migration plan are implemented: workspace setup, storage
extraction, AI client, per-app AI integration, and union-shell manifests. The suite runs
offline except for live AI verification, which requires a local gateway and a loaded model.
