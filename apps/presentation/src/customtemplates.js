/**
 * Templates of your own: any deck saved into Presentations/Templates. They
 * show up in the start gallery next to the built-in starter decks, and a new
 * presentation from one is a copy of the file (saved under its own name on
 * first change). The id "file:<path>" rides the same convention as documents
 * and spreadsheet; this app keeps its own module — AGPL stays out.
 */

import * as C from './cloud.js';

export const TEMPLATE_FOLDER = `${C.FOLDER}/Templates`;
const PREFIX = 'file:';
const OPENABLE = /\.(pptx|potx)$/i;

export function customTemplateId(path) {
  return `${PREFIX}${path}`;
}

/** The file path inside a custom template id, or null for anything else. */
export function customTemplatePath(id) {
  if (typeof id !== 'string' || !id.startsWith(PREFIX)) return null;
  const path = id.slice(PREFIX.length);
  const escaped = TEMPLATE_FOLDER.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const inFolder = new RegExp(`^${escaped}/([^/]+)$`).exec(path);
  return inFolder && OPENABLE.test(inFolder[1]) && !/^\.+$/.test(inFolder[1]) ? path : null;
}

/** The templates among a folder listing: .pptx/.potx files, A to Z. */
export function customTemplatesFrom(items) {
  return (items || [])
    .filter((it) => it && !it.is_dir && !it.isDir && OPENABLE.test(it.name || ''))
    .map((it) => ({ id: customTemplateId(`${TEMPLATE_FOLDER}/${it.name}`), name: it.name.replace(/\.[^.]+$/, ''), path: it.path || `${TEMPLATE_FOLDER}/${it.name}`, modified: it.modified || it.mtime || 0 }))
    .sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' }));
}

/** The templates in the folder; an empty list when it does not exist yet. */
export async function listCustomTemplates() {
  return customTemplatesFrom(await C.listFolder(TEMPLATE_FOLDER));
}

/**
 * The default template: the id ("file:<path>", custom only) a new blank
 * presentation starts from, per this browser. Stored locally until the
 * marketplace channel moves the preference server-side (template-channel
 * design §2.2); consulted lazily, so a deleted template self-heals.
 */
const DEFAULT_KEY = 'presentation:templateDefault';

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
