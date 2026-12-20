# fusion-office API

Document-capability HTTP service for fusion-office. It exposes the operations
from [issue #1](https://github.com/dahai80/fusion-office/issues/1) plus the pptx
leg from [issue #32](https://github.com/dahai80/fusion-office/issues/32) and
nothing else: business rules, extraction orchestration and permit templates stay
in the consuming application (`dahai80/envipermit` is the first consumer).

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/healthz` | Liveness, returns the service version (`/health` is an alias, issue #150) |
| GET | `/readyz` | Readiness |
| POST | `/v1/xlsx/parse` | Multipart `file` (.xlsx) → sheets, tables, merged cells, unparsed regions; `mode=sketch` returns structure only, `sheet`+`region` parse one bounded region (issue #45) |
| POST | `/v1/docx/fill` | Multipart `file` (.docx) + `values` JSON → filled .docx |
| POST | `/v1/docx/parse` | Multipart `file` (.docx) → blocks (headings, paragraphs, tables) |
| POST | `/v1/docx/write` | `markdown` form field → .docx binary (issue #35) |
| POST | `/v1/pptx/parse` | Multipart `file` (.pptx) → slides with title, body lines, speaker notes |
| POST | `/v1/pptx/write` | Optional multipart `file` (.pptx) + `slides` JSON → updated .pptx |
| POST | `/v1/pptx/build` | Required multipart `template` (.pptx) + `slides` JSON (`layout?`, `title`, `body[]`, `notes?`) → new .pptx built on the template's masters/layouts (issue #95) |
| GET | `/v1/templates` | List the bundled Fusion reference masters in repo-root `templates/` (name, kind, MIME, size, sha256) |
| GET | `/v1/templates/{name}` | Serve one bundled master's bytes; name-matched against an allowlist; dir override `FUSION_OFFICE_TEMPLATES_DIR` |
| POST | `/v1/xlsx/write` | `markdown` form field → .xlsx binary; headings become worksheets, pipe tables become rows (W2, #90) |
| POST | `/v1/pdf/write` | `markdown` form field → .pdf binary via reportlab; CJK rides on the built-in STSong-Light CID font (issue #103) |
| POST | `/v1/mppx/write` | `markdown` form field with a task pipe table → MS-Project XML interchange (MSPDI) binary; `.mpp` is closed-binary and out of scope (issue #103) |
| POST | `/v1/ingest/extract-sections` | Multipart `file` (.docx/.xlsx/.pptx) → section-addressed ingest: `sections` + `markdown` + `doc_sha256`; `stream=true` switches to NDJSON; files over 50 MB require `stream=true` (W1, #90) |
| POST | `/v1/rewards/check` | Multipart `file` (.xlsx) + `rules` JSON array → deterministic rule score `{results, integrity, score}` (issue #91) |
| POST | `/v1/extract` | Multipart `file` (.pptx/.docx/.xlsx) → `{name, chars, truncated, outline, text, pages}` for chat-context reads; 10 MB cap, 50k-char text cap (issue #93) |
| POST | `/v1/outcomes` | Rollout-tap outcome record (schema v1 or v2) appended to the JSONL sink |
| GET | `/v1/contracts/{name}` | Serve the byte-identical canonical JSON Schema packaged by `fusion-contracts`; names are allowlisted by its manifest, unknown names return `404` |
| GET | `/v1/rollouts/grep` | Regex retrieval (`q`, `limit` 1-100) over the JSONL sink, zero new storage (issue #45) |

Responses:

- `/v1/xlsx/parse` returns
  `{"sheets": [{"name", "tables": [{"header_row", "headers", "rows", "merged_cells", "range"}], "unparsed_regions"}]}`.
  Tables are rectangular blocks split by fully empty rows and columns. Merged
  cells are flattened (every cell carries the anchor value). A block whose first
  row cannot serve as a unique, non-empty header lands in `unparsed_regions`
  instead of being guessed. Large-sheet pattern (issue #45): with `mode=sketch`
  the response is `{"sheets": [{"name", "rows", "cols", "blocks": [{"range",
  "rows", "cols", "headers"?} | {"range", "rows", "cols", "unparsed": true}]}]}`
  — structure only, no cell data; with `sheet` + `region` (e.g. `B3:F200`,
  optional `SheetName!` prefix) only that region is parsed, capped at 200,000
  cells (over the cap: `422` with a split-it error), and every table's `range`
  and `header_row` stay absolute so sketch and region reads join. The endpoint
  keeps its high-level shape — it is not decomposed into primitive cell reads.
- `/v1/docx/fill` returns the filled binary with `X-Office-Doc-SHA256`
  (hex SHA-256 of the body) and, when a placeholder had no value,
  `X-Office-Unfilled` (comma-separated names). Unknown placeholders become an
  empty string. Placeholders are `{{name}}` in paragraphs, table cells, headers
  and footers, including markers split across Word runs.
- `/v1/pptx/parse` returns
  `{"slides": [{"index", "title", "body", "notes"}]}` with 1-based `index`,
  `body` as text lines in reading order (grouped shapes recursed one level,
  the title shape excluded), and speaker notes as `notes`. The content matches
  what fusion-rag's PPTX extraction produces, in structured form.
- `/v1/pptx/write` takes a `slides` JSON array where each entry is
  `{index?, position?, title?, body?, notes?}`: with `index` (1-based) it modifies that
  slide in place (rewrites the title placeholder, clears and refills the first
  body placeholder or adds a textbox, sets the notes); without `index` it
  appends a new slide on a title+content layout. Omitted fields are left
  untouched; an empty `body` clears the text. Masters and layouts are
  preserved. Without a `file` part it creates a new deck. The response is the
  updated binary with `X-Office-Doc-SHA256`. With `format=markdown` the
  `slides` field carries markdown instead and a fresh deck is generated
  (issue #36): every heading starts a slide (its text becomes the title),
  paragraphs fill the body placeholder (fallback textbox), and pipe tables
  render as real pptx tables; `X-Office-Slide-Count` then counts headings.
  The markdown block model mirrors fusion-artifacts-engine's `office_ingest`
  write-back, so its patch→regenerate path can switch to office-api.
- `/v1/docx/parse` returns `{"blocks": [...]}` in document order:
  `{kind: "heading", level, text}` (Heading 1–6 styles, `Title` maps to
  level 1), `{kind: "para", text}` (empty paragraphs skipped), and
  `{kind: "table", rows}` (cell text stripped). Import into an editor is the
  consumer's job (issue #35).
- `/v1/docx/write` takes a `markdown` form field and returns the .docx binary
  with `X-Office-Doc-SHA256` (issue #35): markdown headings become Heading
  styles at the same level, paragraphs become body paragraphs, pipe tables
  become Word tables (short rows padded with empty cells). `parse` and
  `write` round-trip blocks exactly.
- Artifact envelope (issue #53): every document endpoint accepts an optional
  `artifact_mode` form field. The default stays byte- or content-shaped exactly
  as above. With `artifact_mode=index+preview`:
  - write endpoints (`/v1/docx/write`, `/v1/docx/fill`, `/v1/pptx/write`)
    answer `application/json` instead of binary:
    `{"ok": true, "artifact": {"kind", "name", "size", "sha256", "preview": {"type": "text", "content"}}}`
    where `sha256`/`size` describe the produced bytes and `preview.content` is
    the first 500 whitespace-normalized characters of a reparse;
  - parse endpoints (`/v1/xlsx/parse`, `/v1/docx/parse`, `/v1/pptx/parse`)
    keep their full content and add the same `artifact` block describing the
    *source* upload (`sha256` of the uploaded bytes, the upload's filename);
  - any other `artifact_mode` value is ignored (raw behavior). Consumers:
    fusion-link maps `response.artifact` to task-outcome `artifact_refs`, and
    fusion-ops uplinks it to the artifact index fusion-site renders.
- Files over `FUSION_OFFICE_API_MAX_BYTES` (default 100 MB) get `413`. Malformed input
  gets `422` with FastAPI's `{"detail": ...}` shape. The uploaded template is
  never modified.
- `/v1/extract` (issue #93): plain-text extraction for chat-context reads, the
  capability fusion-site's attachment route used to implement locally with
  JSZip — the site now proxies this endpoint and drops its local parser.
  Contract mirrors the site's reference implementation: pptx slides answer
  `## Slide N` sections with a one-line (~60 chars) outline entry per slide;
  docx answers `word/document.xml` paragraph text; xlsx reads shared strings
  only in v1 (cell values and layout are `/v1/xlsx/parse`'s job; workbooks
  written without a sharedStrings part extract as empty text, honestly).
  Response adds `pages[]` (4,000-char chunks partitioning `text`, plus their
  indices) for the site's paged reads — outline + first page per turn, more
  on demand. Errors are honest: `415` for a format outside pptx/docx/xlsx,
  `422` for a file that does not parse or is empty, `413` over the 10 MB
  upload cap, `truncated: true` when text is clipped at 50,000 chars.
- `/v1/pptx/build` (issue #95): template-based deck assembly — the consumer
  uploads its official master (e.g. a house-style deck) plus a slide plan and
  gets the assembled binary back. Each `slides[]` entry is
  `{layout?, position?, title?, body?, notes?}`; slides append in order on the named
  layout (exact match, then case-insensitive; an unknown name falls back to
  the default title+content layout with a WARNING log — never a 422 for a
  cosmetic mismatch), title/body fill the placeholders (textbox fallback) and
  `notes` sets speaker notes. python-pptx handles masters/layouts natively;
  slide cloning is deliberately out of scope. `position` (issue #102, 1-based
  slot in the final deck, also honored by `/v1/pptx/write` append ops)
  inserts the slide there instead of appending; out-of-range answers 422.
  The template's own slides are dropped by default (master-export fix): the
  uploaded master is a style source, and its example pages must not ride
  into the generated deck — the final deck holds only the `slides[]` pages
  while masters/layouts survive untouched. Pass the `keep_template_slides`
  form field (`true`/`1`/`yes`) to restore append-onto-the-template
  semantics; `position` then counts the template slides too. Dropping uses
  the drop-rel + sldIdLst idiom, so the removed slides' parts, notes and
  images leave the package on save (python-pptx serializes only
  rels-reachable parts).
  The `template` part is required
  (a build without a master is `/v1/pptx/write`'s job); the response carries
  `X-Office-Doc-SHA256`, `X-Office-Slide-Count`, and the template's filename
  in `Content-Disposition`. Supports the `artifact_mode` envelope. Saved
  packages are sanitized against dual-region templates (issue #99): duplicate
  zip entries dedupe to the first (standard-shaped) occurrence and the
  `ppt/generated-content/` ghost tree plus its content-type overrides are
  dropped — a plain python-pptx round-trip otherwise produces packages
  PowerPoint rejects; `/v1/pptx/write` runs the same sanitizer.
- `/v1/pdf/write` + `/v1/mppx/write` (issue #103): the last two write-back
  siblings. PDF mirrors the docx/xlsx markdown semantics — headings, body
  paragraphs, pipe tables render through reportlab (A4, `STSong-Light`
  CID font for CJK without shipping TTFs); the response is
  `application/pdf` with `X-Office-Doc-SHA256` and the write-through
  mirror. MSPDI accepts a task pipe table (recognized headers:
  `task/任务`, `start/开始` as `YYYY-MM-DD`, `duration/工期` in days,
  `deps/依赖`) and answers MS-Project XML
  interchange (UID/ID/Name/Start/Duration/PredecessorLink, milestone on
  0 days) — importable by Project/LibreOffice/Gantt tools; the closed
  `.mpp` binary is honestly out of scope. Deps tokens resolve as row
  numbers (`1`, `1,2`), then as task names (exact, then unique prefix —
  ambiguous prefixes are a 422); no-dep markers (empty, `—`, `-`, `无`,
  `none`, `N/A`) and unknown labels produce no predecessor instead of an
  error, so an LLM draft that writes names never dies (issue #107).
  Both support `artifact_mode`
  (preview = the markdown source, there is no PDF/MSPDI reparse).
- `/v1/docx/snapshot` is deferred to v0.2; consumers ship preview-less.
- `/v1/pptx/*` round-trip is contract-tested: parse a deck, modify it, reparse
  and reopen it with python-pptx (`tests/test_pptx.py`).
- Write-through mirror (W3, #90): markdown-mode writes carry tenant/user from
  `X-Tenant-Id`/`X-Caller-User-Id` and push the markdown source into the
  artifacts-engine store (`artifact.create`, idempotency key
  `{fmt}:{sha256(markdown)}`); the response header `X-Office-Artifact-Id`
  holds the artifact id. Best-effort — mirror failure logs WARNING and never
  fails the write.
- `/v1/rewards/check` (issue #91): deterministic OOXML rule scorer shared by
  fusion-bench (eval) and fusion-trainer (GRPO reward) so reward semantics
  cannot drift between measuring and training. `rules` is a JSON array of
  `{id, args}`; v1 ships the xlsx pack — 28 `excel_answer_*` rules (value
  expectations over computed cell content) and 10 `excel_cell_formula_*`
  rules (shape expectations over the formula string), rule ids following the
  OfficeRL naming (arXiv 2612.13448, Apache-2.0; semantics implemented from
  the fusion-bench task families, no upstream code ported). Semantics:
  pass/fail only; whole-file integrity runs first (`opens`/`repairable`;
  unopenable = score 0.0, rules skipped); an empty rule list scores 0.0;
  `unsupported_rule`/`runtime_error` (including a formula the built-in
  evaluator cannot resolve — never guessed) fail the rule and log loud.
  Computed values come from the workbook's cached results, with a small
  deterministic formula evaluator (arithmetic, comparisons, SUM/AVERAGE/MIN/
  MAX/COUNT/ROUND/IF/CONCAT/UPPER/LOWER/LEN) filling the gap when the
  producer wrote no cache. `fmt` is `xlsx` only in v1; `docx`/`pptx` answer
  `422` rather than score an ungraded format.

## Deck identity and tenant isolation

All deck state routes (`compile`, `manifest`, `preview`, `slides`, `artifact`) and
all stateful deck MCP tools require `X-Fusion-Caller`. Only the public deck
schema tool/route is anonymous. The trusted shell or BFF must mint this header
server-side after authenticating the caller; browsers never choose identity.

The value is `<base64url-json>.<lowercase-hex-hmac-sha256>`, where the JSON has
`tenant_id`, `owner_id`, `role`, and integer `exp` (Unix seconds). The signature
covers the exact encoded JSON bytes and uses `FUSION_OFFICE_IDENTITY_HMAC_KEY`.
Set a random secret of at least 32 bytes in the environment or the gitignored
`services/office-api/.env.local`; `start.sh` refuses to start without one.
Never commit or expose that key to a browser. Consumers can use the test/helper
`office_api.identity.caller_headers` to mint integration-test headers, not as a
public token endpoint.

Creation persists `tenant_id`, `owner_id`, `created_at`, and `acl`. Reads and
writes allow the same-tenant owner, a same-tenant owner id in `acl`, or an
explicit `admin` role. Deck records live in a SQLite WAL store
(`workspace/decks.db`, issue #141): the single source of truth for deck
metadata, with `expected_revision` compare-and-swap applied inside a
`BEGIN IMMEDIATE` transaction so concurrent workers fail loud with
`RevisionMismatchError` (HTTP 409) instead of overwriting each other.
`FUSION_OFFICE_DECK_REVISION_TTL` (default `10`) caps how many newest
revision descriptors each record retains; released blobs are refcounted and
unlinked at zero. Artifact bytes are content-addressed under
`workspace/blobs/<xx>/<sha256>` (deduplicated by digest, mode 0600). Deck
workspaces written by earlier versions keep their per-deck `state.json`;
the first read imports it into the store and the file stays as a backup,
and its path-based artifact descriptors remain readable. Legacy records
missing tenant/owner are quarantined even
from admins; no claim endpoint exists yet. Missing/invalid/expired identity is
`401`, cross-tenant access is `403 E_DECK_FORBIDDEN`, quarantine is
`403 E_DECK_QUARANTINED`, and missing key configuration is
`503 E_IDENTITY_CONFIGURATION` on the HTTP routes (over MCP the same
misconfiguration surfaces as a generic tool error, still fail-closed). Denied
access logs caller tenant, caller owner,
deck id, operation, integer timestamp, and reason without logging tokens or
document content. Upstream shell integration is tracked in
[dahai80/fusion-site#258](https://github.com/dahai80/fusion-site/issues/258).

## Signed deck artifact blobs

Compile and patch responses expose `pptx_artifact_id`, `pptx_url`, `sha256` and
`size_bytes`; HTTP and MCP previews expose `png_artifact_id`, `png_url`,
`sha256` and `size_bytes`. Existing `pptx_uri` and `image_uri` fields remain
compatibility aliases. The new ids are opaque and responses never expose host
filesystem paths.

`GET /v1/artifacts/{artifact_id}` accepts the signed query parameters in the
returned URL (default lifetime 300 seconds) or `Authorization: Bearer <token>`.
A supplied `X-Fusion-Caller` must match the signed tenant and pass current
owner/ACL/admin authorization. The response has the artifact MIME,
`Content-SHA256`, `X-Artifact-Deck-Id`, `X-Artifact-Revision`, and
`Cache-Control: private, no-store`. Consumers must verify the downloaded bytes;
`office_api.artifact_blobs.download_verified` retries one digest mismatch then
raises `ArtifactIntegrityError`. Invalid/expired credentials are `401`,
tenant mismatch `403`, unknown artifacts `404`, and storage digest mismatch
`409 E_ARTIFACT_INTEGRITY`.

The shared HMAC key must reach the service through systemd's protected
`EnvironmentFile` as documented in `docs/deploy.md`. Migration of fusion-site's
VisualQA consumers to these fields must be completed in the upstream site
repository; it cannot be wired from this checkout.

## Run

```bash
cd /Users/dahai/fusion
source .venv/bin/activate
cd fusion-office/services/office-api
pip install -e ".[test]"

./start.sh start          # 127.0.0.1:11492, log in dev/office-api.log
./start.sh status
./start.sh stop

python -m pytest tests -q
```

Environment (resolved through `fusion_core.config`, per `architecture/config-conventions.md`):

- `FUSION_OFFICE_API_PORT` (default `11492`, registered as `fusion-office-api` in `architecture/port-registry.yaml`)
- `FUSION_OFFICE_API_MAX_BYTES` (default `104857600`)
- `FUSION_OFFICE_API_LOG_LEVEL` (default `INFO`)
- `FUSION_OFFICE_API_RENDER_TIMEOUT_S` (default `60`; per-process LibreOffice and pdftoppm cap, raised from 10 seconds because fresh macOS font profiles exceeded that bound)
- `FUSION_OFFICE_API_RENDER_MEMORY_FLOOR_BYTES` (default `1073741824`; previews queue while free memory sits below the floor and fail loud after the render timeout)
- `FUSION_OFFICE_IDENTITY_HMAC_KEY` (required for startup; random secret of at least 32 bytes)

Preview rendering is hardened (issue #144): the throwaway LibreOffice profile
starts with macro execution disabled (`DisableMacrosExecution`), the uploaded
deck is sanitized before rendering — `Basic/`, `Scripts/`, and
`vbaProject.bin` parts stripped, external `http(s)/file/ftp` relationships
removed so the renderer cannot fetch remote content — soffice runs with
`--norestore --nolockcheck --nofirststartwizard`, on Linux inside a user+net
namespace via `unshare` when the host supports it (fail-soft to
sanitization-only otherwise), and both soffice and pdftoppm run in their own
process group so a timeout SIGKILLs the whole tree with no zombies. Each
concurrent render still gets its own `UserInstallation` profile, removed
afterwards.

The service binds to the loopback interface only. It makes no outbound calls.
The process titles itself `fusion-office-api serve :<port>` via `setproctitle`.

## PPTX compliance gate (issue #145)

Every emitted `.pptx` (compile, patch, build, host-saved round-trips) can be
checked with `office_api.pptx_validate.validate_pptx(path)`, which the
compliance suite (`tests/test_pptx_compliance.py`) runs over the 20
deterministic golden decks in `tests/fixtures/golden_decks/` (generated by
`scripts/build-golden-decks.py`; simple/complex/master/patched deck families,
no external provenance). The gate has two legs:

- **Zip-structure lint (always on)**: duplicate entries (the dual-region
  ghost-tree trap), dangling package relationships, parts missing from
  `[Content_Types].xml`, and absolute/escaping entry names.
- **ECMA-376 XSD validation (when the bundle is present)**: each
  PresentationML/DrawingML/ChartML part is validated against the 5th
  edition Part 1 schemas via lxml. Fetch and lay out the bundle with
  `python scripts/fetch-ecma376-xsds.py` (downloads once into
  `~/.cache/fusion-office/ecma376-xsd/`, prints the directory to export as
  `FUSION_OFFICE_ECMA376_XSD_DIR`). Without the env var the XSD leg skips
  with a loud log; the zip lint still runs.

CI runs both legs plus a real LibreOffice `--convert-to pptx` round-trip
(re-validate + python-pptx reopen) in the `office-api-compliance` job of
`.github/workflows/test.yml`. PowerPoint / Keynote / WPS have no CI host —
`docs/pptx-compliance-manual-gate.md` is the pre-release checklist for those.

## Licensing

Apache-2.0, like the rest of the first-party code in fusion-office. The apps under
`apps/` keep their own licenses (`apps/spreadsheet` is AGPL-3.0-only).
