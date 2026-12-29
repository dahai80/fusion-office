---
doc_id: fusion-office/harmony-readme
product: fusion-office
class: app
entry: guided-ui
doc_type: readme
title: { zh: "HarmonyOS HAP 外壳（issue #165）", en: "HarmonyOS HAP shell (issue #165)" }
audience: developer
status: draft
version: 0.1.0
updated: 2026-12-29
owner: "@dahai"
source_of_truth:
  - harmony/README.md
---

# HarmonyOS (HAP) shell — placeholder

Will host the DevEco Studio HAP project in Phase 3 (issue #165). The HAP
project embeds a lightweight loopback HTTP server that serves the five static
app builds from rawfile and a single Web component loading
`http://127.0.0.1:<port>/<app>/`. Phase 1 staging lives in
`scripts/build-hap.mjs` (`npm run harmony:build`).
