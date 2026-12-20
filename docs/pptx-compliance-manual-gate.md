---
doc_id: fusion-office/pptx-compliance-manual-gate
product: fusion-office
class: app
entry: developer
doc_type: guide
title: { zh: "PPTX 合规手动门（issue #145）", en: "PPTX compliance manual gate (issue #145)" }
audience: operator
status: stable
version: 1.0.0
created: 2026-12-20
updated: 2026-12-20
owner: "@dahai"
source_of_truth:
  - docs/pptx-compliance-manual-gate.md
---

# PPTX Compliance Manual Gate (issue #145)

The automated gate (`.github/workflows/test.yml` → `office-api-compliance`)
covers zip-structure lint, ECMA-376 XSD validation, and a LibreOffice
round-trip on Linux. Three closing hosts have no CI runner and stay a
manual gate, run before each release that touches deck emit paths
(`compile_deck`, `patch`, `build_deck`, preview sanitization):

| Host | Where | When |
|------|-------|------|
| PowerPoint (macOS + Windows) | any 365 / 2019+ install | deck-path changes |
| Keynote (macOS) | current stable | deck-path changes |
| WPS Office | current stable | deck-path changes |

## Procedure (per host)

1. Fetch a freshly compiled deck from a running office-api:
   `curl -s -H "X-Fusion-Caller: <signed caller>" "http://127.0.0.1:11492/v1/decks/<id>/artifacts/pptx?revision=<n>" -o deck.pptx`
   (or download the signed `pptx_url` returned by compile/patch).
2. Open the deck by double-click, not via an import dialog — the repair
   prompt only triggers on the native open path.
3. Check **no repair/recovery dialog** appears ("PowerPoint found a problem
   with content", "Keynote needs to repair", WPS repair banner).
4. Save from within the host (⌘S / Ctrl+S / WPS save) to a new file.
5. Re-open the saved file: same slide count, no layout drift on the first
   and last slides, notes preserved.
6. Run `python -m office_api.pptx_validate <saved file>` (zip lint leg) on
   the host-saved file — it must still pass, since hosts may rewrite the
   package.

## Pass criteria

All three hosts: steps 3 and 5 clean, and the host-saved file passes the
zip lint. Any failure is a compliance regression: file the issue with the
host version, the offending deck fixture (from
`tests/fixtures/golden_decks/`), and `pptx_validate` output.

## Recording

Record the pass in the release issue (`host versions + date + deck fixture
set used`). A release that skips the manual gate must say so explicitly in
the release notes.
