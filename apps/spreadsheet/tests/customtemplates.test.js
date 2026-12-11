import { afterEach, describe, it, expect, vi } from 'vitest';

// The puter adapter needs a live session for its writes; the unit tests stub
// the filesystem seam the module actually touches.
const files = vi.hoisted(() => new Map());
vi.mock('../src/lib/puter.js', async (importOriginal) => ({
  ...await importOriginal(),
  fileExists: async (path) => files.has(path),
  writeFile: async (path, blob, { overwrite = true } = {}) => {
    if (!overwrite && files.has(path)) throw new Error('A file with this name already exists');
    files.set(path, blob); return { path };
  },
}));

import { customTemplateId, customTemplatePath, customTemplatesFrom, templatePathFor, templateExists, saveAsTemplate, getDefaultTemplate, setDefaultTemplate, TEMPLATE_FOLDER } from '../src/core/customtemplates.js';

afterEach(() => { localStorage.removeItem('fusion-office.spreadsheet.templateDefault'); });

describe('custom templates', () => {
  it('round-trips ids and tells them from built-in ones', () => {
    const id = customTemplateId('Spreadsheets/Templates/Invoice.xlsx');
    expect(id).toBe('file:Spreadsheets/Templates/Invoice.xlsx');
    expect(customTemplatePath(id)).toBe('Spreadsheets/Templates/Invoice.xlsx');
    expect(customTemplatePath('budget')).toBeNull();
    expect(customTemplatePath('file:')).toBeNull();
    expect(customTemplatePath(null)).toBeNull();
    expect(TEMPLATE_FOLDER).toBe('Spreadsheets/Templates');
    expect(templatePathFor('Invoice')).toBe('Spreadsheets/Templates/Invoice.xlsx');
    expect(templatePathFor('Invoice.xlsx')).toBe('Spreadsheets/Templates/Invoice.xlsx');
    expect(templatePathFor('Invoice.XLSX')).toBe('Spreadsheets/Templates/Invoice.xlsx');
  });

  it('keeps only .xlsx files of a folder listing, A to Z', () => {
    const list = customTemplatesFrom([
      { name: 'Zeta.xlsx', path: 'Spreadsheets/Templates/Zeta.xlsx', modified: 5 },
      { name: 'notes.csv', path: 'Spreadsheets/Templates/notes.csv' },
      { name: 'Sub', path: 'Spreadsheets/Templates/Sub', is_dir: true },
      { name: 'alpha 2.xlsx', path: 'Spreadsheets/Templates/alpha 2.xlsx', modified: 9 },
      { name: 'alpha 10.xlsx', path: 'Spreadsheets/Templates/alpha 10.xlsx' },
    ]);
    expect(list.map((t) => t.name)).toEqual(['alpha 2', 'alpha 10', 'Zeta']);
    expect(list[2]).toEqual({ id: 'file:Spreadsheets/Templates/Zeta.xlsx', name: 'Zeta', path: 'Spreadsheets/Templates/Zeta.xlsx', modified: 5 });
    expect(customTemplatesFrom(null)).toEqual([]);
  });

  it('writes a template under the sanitized name and checks existence', async () => {
    files.clear();
    const saved = await saveAsTemplate(new Blob(['a']), 'Report');
    expect(saved).toEqual({ path: 'Spreadsheets/Templates/Report.xlsx', name: 'Report' });
    expect(await templateExists('Report')).toBe(true);
    expect(await templateExists('Other')).toBe(false);
  });

  it('opens only an .xlsx file inside the Templates folder', () => {
    expect(customTemplatePath('file:Spreadsheets/Templates/Invoice.xlsx')).toBe('Spreadsheets/Templates/Invoice.xlsx');
    for (const outside of ['file:/etc/passwd', 'file:Spreadsheets/Report.xlsx', 'file:Spreadsheets/Templates/../Report.xlsx', 'file:Spreadsheets/Templates/sub/A.xlsx', 'file:Spreadsheets/Templates/notes.csv', 'file:', 'budget']) {
      expect(customTemplatePath(outside)).toBeNull();
    }
  });
});

describe('default template', () => {
  it('stores a valid custom id and refuses anything else', () => {
    setDefaultTemplate('file:Spreadsheets/Templates/Invoice.xlsx');
    expect(getDefaultTemplate()).toBe('file:Spreadsheets/Templates/Invoice.xlsx');
    setDefaultTemplate('budget');
    expect(getDefaultTemplate()).toBeNull();
    setDefaultTemplate('file:/etc/passwd');
    expect(getDefaultTemplate()).toBeNull();
    setDefaultTemplate(null);
    expect(getDefaultTemplate()).toBeNull();
  });
});
