import { renderMarkdownDom } from '@fusion-office/markdown';
import { el } from '../lib/dom.js';

// Markdown rendering for task descriptions, comments, and briefs. Parsing and
// DOM building live in the shared @fusion-office/markdown package (GFM tables,
// task lists, strikethrough, mermaid fences); this module only adapts its
// fragment to the pm DOM helpers and container conventions.

export function markdownFragment(text) {
    return renderMarkdownDom(text);
}

export function markdownView(text, extraClass = '') {
    const wrap = el(`div.md${extraClass ? `.${extraClass}` : ''}`);
    wrap.append(markdownFragment(text));
    return wrap;
}
