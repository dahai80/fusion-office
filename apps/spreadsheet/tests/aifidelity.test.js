import { describe, it, expect } from 'vitest';
import { Workbook } from '../src/core/workbook.js';
import { runTool } from '../src/core/aitools.js';
import { workbookDiff, createFidelityGraders } from '../src/core/aifidelity.js';

const env = (wb) => ({ sheetId: () => wb.activeSheetId });
const clone = (wb) => new Workbook(wb.toJSON());
const graders = (wb) => createFidelityGraders({ before: () => wb.toJSON() });

describe('workbookDiff', () => {
    it('reports changed, added and removed cells with their refs', () => {
        const before = new Workbook({ sheets: [{ name: 'Sheet1', cells: { '0,0': { v: 1 }, '1,1': { v: 2 } } }] });
        const after = new Workbook({ sheets: [{ name: 'Sheet1', cells: { '0,0': { v: 9 }, '2,0': { v: 3 } } }] });
        const refs = workbookDiff(before.toJSON(), after.toJSON()).map(d => d.ref).sort();
        expect(refs).toEqual(['Sheet1!A1', 'Sheet1!A3', 'Sheet1!B2']);
    });

    it('is empty for identical workbooks', () => {
        const wb = new Workbook({ sheets: [{ name: 'S', cells: { '0,0': { v: 1 } } }] });
        expect(workbookDiff(wb.toJSON(), wb.toJSON())).toEqual([]);
    });
});

describe('fidelity graders (#68 leg C)', () => {
    it('scores a clean in-region write 1', async () => {
        const wb = new Workbook({ sheets: [{ name: 'Sheet1', cells: {} }] });
        const state = clone(wb);
        const input = { start_cell: 'B2', values: [[1, 2], [3, 4]] };
        runTool(state, 'write_cells', input, env(wb));
        expect(await graders(wb).score(state, { calls: [{ name: 'write_cells', input }] })).toBe(1);
    });

    it('scores a candidate that changes nothing 0', async () => {
        const wb = new Workbook({ sheets: [{ name: 'Sheet1', cells: { '0,0': { v: 1 } } }] });
        const state = clone(wb);
        const input = { start_cell: 'A1', values: [[1]] };
        expect(await graders(wb).score(state, { calls: [{ name: 'write_cells', input }] })).toBe(0);
    });

    it('scores a write that introduces a spreadsheet error 0.1', async () => {
        const wb = new Workbook({ sheets: [{ name: 'Sheet1', cells: {} }] });
        const state = clone(wb);
        const input = { start_cell: 'A1', values: [['=1/0']] };
        runTool(state, 'write_cells', input, env(wb));
        expect(await graders(wb).score(state, { calls: [{ name: 'write_cells', input }] })).toBe(0.1);
    });

    it('scores stored damage outside the declared region 0.25', async () => {
        const wb = new Workbook({ sheets: [{ name: 'Sheet1', cells: {} }] });
        const state = clone(wb);
        runTool(state, 'write_cells', { start_cell: 'A1', values: [[1]] }, env(wb));
        // Damage the candidate's calls do not declare: the grader checks the
        // state against the regions the plan itself names, so a write that
        // lands outside them (a spill's stored footprint, a stray tool) fails.
        runTool(state, 'write_cells', { start_cell: 'Z9', values: [['gone']] }, env(wb));
        expect(await graders(wb).score(state, { calls: [{ name: 'write_cells', input: { start_cell: 'A1', values: [[1]] } }] })).toBe(0.25);
    });

    it('scores a structural tool on whether anything changed at all', async () => {
        const wb = new Workbook({ sheets: [{ name: 'Sheet1', cells: { '0,0': { v: 1 } } }] });
        const state = clone(wb);
        runTool(state, 'insert_rows', { before_row: 1, count: 2 }, env(wb));
        expect(await graders(wb).score(state, { calls: [{ name: 'insert_rows', input: { before_row: 1, count: 2 } }] })).toBe(1);
        expect(await graders(wb).score(clone(wb), { calls: [{ name: 'freeze_panes', input: { rows: 0, columns: 0 } }] })).toBe(0);
    });
});
