# @fusion-office/markdown

Shared GFM markdown rendering for fusion-office apps, plus lazy mermaid diagram
rendering. Used by the pm app (task descriptions, comments, briefs) and by the
AI assistant panes in pm and documents.

- `parseGfm(text)` — mdast tree via `mdast-util-from-markdown` + GFM extensions
- `renderMarkdownDom(text)` — `DocumentFragment`, built with DOM APIs only
  (never `innerHTML`); supports GFM tables, strikethrough, task lists,
  autolinks; ```mermaid fences render as code blocks tagged with
  `data-md-mermaid` for later upgrade
- `upgradeMermaidFences(container)` — async; replaces tagged fences with
  sanitized mermaid SVGs (lazy-loads `mermaid`; failures keep the code block)
- `renderMermaidSvg(code)` — raw mermaid render (lazy import)
- `safeHref(url)` — http(s)-only URL whitelist; returns `null` otherwise

Security posture: no `innerHTML`, links restricted to `http(s)` with
`rel="noopener noreferrer nofollow ugc"` + `target="_blank"`, mermaid runs with
`securityLevel: 'strict'` and `htmlLabels: false`, and rendered SVGs have
`on*` attributes and `<script>` elements stripped.
