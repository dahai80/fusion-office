import { linearToOmml, ommlToLinear } from '../engine/math-linear.js';

// Turn `$…$` and `$$…$$` spans left in imported Markdown text into real equations.
// The span content is a LaTeX/UnicodeMath mix; unknown control words degrade to
// literal text inside the equation instead of failing the import.
const MAX_MATH = 200;

function findSpan(text) {
    for (let i = text.indexOf('$'); i >= 0; i = text.indexOf('$', i + 1)) {
        if (text[i - 1] === '\\') continue;
        if (text[i + 1] === '$') {
            const end = text.indexOf('$$', i + 2);
            if (end < 0) continue;
            const linear = text.slice(i + 2, end).trim();
            if (!linear) continue;
            return { start: i, end: end + 2, display: true, linear };
        }
        const end = text.indexOf('$', i + 1);
        if (end < 0) continue;
        const linear = text.slice(i + 1, end);
        // "$5 and $6" stays currency: inline content may not begin or end with
        // a space, and currency amounts sit right against their dollar signs.
        if (!linear.trim() || /^\s|\s$/.test(linear) || linear.includes('\n')) continue;
        return { start: i, end: end + 1, display: false, linear };
    }
    return null;
}

// A display equation gets its own paragraph, as the Equation button does.
function placeDisplay(model, start, end, xml, text) {
    const lineStart = model.text.lastIndexOf('\n', start - 1) + 1;
    if (model.text.slice(lineStart, start).trim()) { model.select(start, start); model.replace('\n'); start++; end++; }
    const lineEnd = model.text.indexOf('\n', end);
    if (model.text.slice(end, lineEnd < 0 ? model.text.length : lineEnd).trim()) { model.select(end, end); model.replace('\n'); }
    model.select(start, end);
    model.insertMathRun({ xml, text });
}

export function importMath(model) {
    let applied = 0;
    while (applied < MAX_MATH) {
        const span = findSpan(model.text);
        if (!span) break;
        try {
            const xml = linearToOmml(span.linear, { display: span.display });
            const text = (ommlToLinear(xml) || span.linear).replace(/\s+/g, ' ').trim() || 'Equation';
            model.select(span.start, span.end);
            if (span.display) placeDisplay(model, span.start, span.end, xml, text);
            else model.insertMathRun({ xml, text });
        } catch (error) {
            console.warn('[documents] equation import stopped at an unconvertible span:', error?.message || error);
            break;
        }
        applied++;
    }
    return applied;
}
