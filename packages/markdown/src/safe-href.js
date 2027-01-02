// Links are restricted to http(s); anything else (javascript:, data:, ...)
// renders as plain text. Mirrors apps/pm/src/lib/markdown.js safeHref.
export function safeHref(url) {
    const trimmed = String(url ?? '').trim();
    if (!/^https?:\/\/\S+$/i.test(trimmed)) return null;
    if (/["'<>`]/.test(trimmed)) return null;
    return trimmed;
}
