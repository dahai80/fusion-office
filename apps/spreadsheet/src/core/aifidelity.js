// Issue #68 leg C: structural fidelity graders for execution-level
// selection. The bench fidelity probes (issue #67 family, DELEGATE-52)
// judge a write by what changed in the workbook, not by what the plan
// claimed; these graders port the same checks onto the sandbox state the
// selection grades: a candidate that writes nothing scores 0, one that
// introduces spreadsheet errors scores 0.1, one that changes cells outside
// the region its calls declare (spill damage, the bench corruption probe)
// scores 0.25, and a clean in-region write scores 1. Structural tools
// (insert rows, manage sheets, ...) shift whole regions by design, so they
// are judged on "did anything change at all" plus the error check only.

import { parseKey, cellName } from './cell.js';
import { resolveRange } from './aitools.js';
import { isError } from './formula/functions.js';
import { Workbook } from './workbook.js';

// Tools whose change stays inside the range their arguments declare.
const REGION_TOOLS = new Set([
    'write_cells', 'fill_formula', 'clear_range', 'format_cells', 'sort_range',
    'add_conditional_format', 'add_dropdown', 'add_note', 'create_table',
]);

const cellSignature = (cell) => {
    if (!cell) return '';
    return JSON.stringify([cell.v ?? null, cell.f ?? null, cell.s ?? null, cell.note ?? null]);
};

/** Cells that differ between two workbook JSON snapshots, as {sheet, key, ref, before, after}. */
export function workbookDiff(before, after) {
    const out = [];
    const sheetsBefore = new Map((before?.sheets || []).map(sheet => [sheet.name, sheet.cells || {}]));
    const sheetsAfter = new Map((after?.sheets || []).map(sheet => [sheet.name, sheet.cells || {}]));
    for (const name of new Set([...sheetsBefore.keys(), ...sheetsAfter.keys()])) {
        const a = sheetsBefore.get(name) || {};
        const b = sheetsAfter.get(name) || {};
        for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
            if (cellSignature(a[key]) !== cellSignature(b[key])) {
                const { r, c } = parseKey(key);
                out.push({ sheet: name, key, ref: `${name}!${cellName(r, c)}`, before: a[key] || null, after: b[key] || null });
            }
        }
    }
    return out;
}

// Everything but the cells: sheet rows/columns, widths, filters, charts,
// tables, names, pivots — the surface structural tools act on.
const shapeJSON = (json) => JSON.stringify({ ...(json || {}), sheets: (json?.sheets || []).map(sheet => ({ ...sheet, cells: {} })) });

// The error a cell shows, evaluated in the workbook it belongs to: written
// formulas store only their text (the value fills in at evaluation), so a
// plain field read cannot see an error the engine has not materialized.
// A spill's own cells never reach the stored map either — grading spill
// damage stays with the server-side validator family (office-api, #68).
function formulaError(wb, sheetName, entry) {
    const cell = entry.after ?? entry.before;
    if (!cell) return null;
    if (isError(cell.v)) return cell.v.error ?? '#VALUE!';
    if (cell.f == null) return null;
    const sheet = wb.sheets.find(s => s.name === sheetName);
    if (!sheet) return null;
    const { r, c } = parseKey(entry.key);
    const value = wb.evaluateText(sheet.id, r, c, cell.f);
    return isError(value) ? (value.error ?? '#VALUE!') : null;
}

// The regions a call declares, resolved against the sandbox state; a call
// that names nothing resolvable simply contributes no region.
function declaredRegions(state, call) {
    const args = call.input || {};
    const texts = [];
    for (const key of ['range', 'cell']) if (args[key]) texts.push(String(args[key]));
    if (call.name === 'write_cells' && args.start_cell) texts.push(String(args.start_cell));
    const out = [];
    for (const text of texts) {
        for (const part of text.split(',')) {
            try {
                const found = resolveRange(state, part, state.activeSheetId);
                out.push({
                    sheetId: found.sheetId,
                    range: found.range,
                    // A write_cells block starts at one cell and extends by the
                    // shape of its values, which the range text alone does not carry.
                    block: call.name === 'write_cells'
                        ? { rows: Array.isArray(args.values) ? args.values.length : 0, cols: Array.isArray(args.values?.[0]) ? args.values[0].length : 0 }
                        : null,
                });
            } catch { /* unresolvable: no region from this argument */ }
        }
    }
    return out;
}

/** Whether a changed cell lies inside at least one declared region. */
function insideAny(regions, sheetId, r, c) {
    return regions.some((region) => {
        if (region.sheetId !== sheetId) return false;
        const { r1, c1 } = region.range;
        const r2 = region.block?.rows ? r1 + region.block.rows - 1 : region.range.r2;
        const c2 = region.block?.cols ? c1 + region.block.cols - 1 : region.range.c2;
        return r >= r1 && r <= r2 && c >= c1 && c <= c2;
    });
}

/**
 * Graders for selectByExecution: score(state, candidate) -> [0, 1].
 * `before` is the pre-state JSON, or a function returning it (the live
 * workbook, snapshotted at grading time — the sandbox never touched it).
 */
export function createFidelityGraders({ before }) {
    return {
        score: async (state, candidate) => {
            const beforeJSON = typeof before === 'function' ? before() : before;
            const after = state.toJSON();
            const diff = workbookDiff(beforeJSON, after);
            const calls = candidate.calls || [];
            const structural = calls.some(call => !REGION_TOOLS.has(call.name));
            const changed = diff.length > 0 || shapeJSON(beforeJSON) !== shapeJSON(after);
            const beforeWb = new Workbook(beforeJSON);
            const errors = diff.filter((entry) => {
                const afterError = formulaError(state, entry.sheet, { ...entry, after: entry.after, before: null });
                if (!afterError) return false;
                return formulaError(beforeWb, entry.sheet, { ...entry, after: null, before: entry.before }) !== afterError;
            }).length;
            if (!changed) return 0;
            if (errors) return 0.1;
            if (structural) return 1;
            // Out-of-region damage: only meaningful when at least one region
            // resolved; otherwise the check is skipped (fail-soft).
            let regions = [];
            for (const call of calls) if (REGION_TOOLS.has(call.name)) regions = regions.concat(declaredRegions(state, call));
            if (!regions.length) return 1;
            const sheetIds = new Map(after.sheets.map(sheet => [sheet.name, sheet.id]));
            let violations = 0;
            for (const entry of diff) {
                const { r, c } = parseKey(entry.key);
                if (!insideAny(regions, sheetIds.get(entry.sheet), r, c)) violations++;
            }
            return violations ? 0.25 : 1;
        },
    };
}
