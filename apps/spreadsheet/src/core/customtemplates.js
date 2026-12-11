/**
 * Templates of your own: any workbook saved into Spreadsheets/Templates.
 * They show up in the template picker next to the built-in ones, and a new
 * workbook from one starts as a copy of the file (saved under its own name
 * on first change). The id "file:<path>" travels in the #/template/<id>
 * route like the built-in ids do.
 *
 * Same shape as documents' customtemplates.js (the reference), but AGPL
 * stays inside this app: no shared module across the license wall.
 */

import * as P from '../lib/puter.js';

export const TEMPLATE_FOLDER = `${P.FOLDER}/Templates`;
const PREFIX = 'file:';
const OPENABLE = /\.(xlsx)$/i;

export function customTemplateId(path) {
  return `${PREFIX}${path}`;
}

/**
 * The file path inside a custom template id, or null for built-in ids and
 * for anything outside the Templates folder: an address typed by hand must
 * not make the app read and copy an arbitrary file.
 */
export function customTemplatePath(id) {
  if (typeof id !== 'string' || !id.startsWith(PREFIX)) return null;
  const path = id.slice(PREFIX.length);
  const escaped = TEMPLATE_FOLDER.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const inFolder = new RegExp(`^${escaped}/([^/]+)$`).exec(path);
  return inFolder && OPENABLE.test(inFolder[1]) && !/^\.+$/.test(inFolder[1]) ? path : null;
}

/** The templates among a folder listing: .xlsx files, A to Z. */
export function customTemplatesFrom(items) {
  return (items || [])
    .filter((it) => it && !it.is_dir && !it.isDir && OPENABLE.test(it.name || ''))
    .map((it) => ({ id: customTemplateId(`${TEMPLATE_FOLDER}/${it.name}`), name: it.name.replace(/\.[^.]+$/, ''), path: it.path || `${TEMPLATE_FOLDER}/${it.name}`, modified: it.modified || 0 }))
    .sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' }));
}

/** The templates in the folder; an empty list when the folder is not there yet. */
export async function listCustomTemplates() {
  let items = [];
  try {
    items = await P.listDir(TEMPLATE_FOLDER);
  } catch (e) {
    if (P.isNotFound?.(e)) return [];
    throw e;
  }
  return customTemplatesFrom(items);
}

/** Where a template of this name is written: "Report" names Report.xlsx. */
export function templatePathFor(name) {
  return `${TEMPLATE_FOLDER}/${P.sanitizeName(name.replace(/\.xlsx$/i, ''))}.xlsx`;
}

export async function templateExists(name) {
  return P.fileExists(templatePathFor(name));
}

/** Write the workbook bytes as a template. Resolves { path, name }. */
export async function saveAsTemplate(blob, name, { overwrite = false } = {}) {
  const clean = P.sanitizeName(name.replace(/\.xlsx$/i, ''));
  if (!clean) throw new Error('Enter a name');
  const path = templatePathFor(clean);
  await P.writeFile(path, blob, { overwrite });
  return { path, name: clean };
}

export async function deleteTemplate(path) {
  await P.deleteFile(path);
}

/**
 * The default template: the id ("file:<path>", custom only) a blank #/new
 * starts from, per this browser. Stored locally until the marketplace
 * channel moves the preference server-side (template-channel design §2.2);
 * consulted lazily at route time, so a deleted template self-heals to blank.
 */
const DEFAULT_KEY = 'fusion-office.spreadsheet.templateDefault';

export function getDefaultTemplate() {
  try {
    const id = localStorage.getItem(DEFAULT_KEY);
    return typeof id === 'string' && customTemplatePath(id) ? id : null;
  } catch { return null; }
}

export function setDefaultTemplate(id) {
  try {
    if (id && customTemplatePath(id)) localStorage.setItem(DEFAULT_KEY, id);
    else localStorage.removeItem(DEFAULT_KEY);
  } catch { /* private mode: the default just does not stick */ }
}
