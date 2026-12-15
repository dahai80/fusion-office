// The tools the Documents assistant can call on the open document. Each one
// works on the editor's model inside engine.execute, so a call is one undo
// step; reading calls never change anything. The descriptions are what the
// model sees, so they say when to prefer another tool and what each returns.

import { tableCells } from '../engine/tables.js';
import { paragraphText, paragraphLength } from '../engine/model.js';
import { hasMarkdown, parseMarkdownBlocks } from './markdown-doc.js';
import { buildAppPrompt } from '@fusion-office/ai-client';

const MAX_READ = 20000;
const MAX_ROWS = 500;
const MAX_COLUMNS = 32;

const str = (description, extra = {}) => ({ type: 'string', description, ...extra });
const num = description => ({ type: 'number', description });
const bool = description => ({ type: 'boolean', description });

const fn = (name, description, properties = {}, required = []) => ({
    type: 'function',
    function: { name, description, parameters: { type: 'object', properties, required, additionalProperties: false } },
});

export const TOOLS = [
    fn('get_document_info', 'The document title, the paragraph count, the tables, the paragraph style names, the outline (headings with their page) and the current selection. Call this first to learn what the document holds.'),
    fn('read_document', 'Read the document text (or just the selection) in order, one paragraph per line with its index. Long documents are cut; read again from the last index or use find_text.', {
        scope: str('"selection" or "document" (default "document").', { enum: ['selection', 'document'] }),
        start: num('First paragraph index to read (0-based, default 0).'),
        count: num('How many paragraphs to read (default 200, at most 500).'),
    }),
    fn('find_text', 'Find paragraphs whose text contains some words. Returns their index and a short excerpt, up to 40 matches.', {
        query: str('Text to look for, matched without regard to case.'),
        match_case: bool('Match upper and lower case exactly (default false).'),
    }, ['query']),
    fn('insert_text', 'Insert text at the caret, at the start, or at the end of the document. Use a newline between paragraphs; to make list items, insert the lines and then call format_text with list.', {
        text: str('The text to insert.'),
        where: str('"cursor" (default), "start" or "end".', { enum: ['cursor', 'start', 'end'] }),
    }, ['text']),
    fn('replace_selection', 'Replace the selected text with new text. The selection must not be empty. Use insert_text when nothing is selected.', {
        text: str('The text that replaces the selection.'),
    }, ['text']),
    fn('format_text', 'Format the selection (or, with target "document", the whole document): bold, italic, underline, strikethrough, font, size, color, highlight, alignment, line spacing, paragraph style, and lists. Give only the properties to change.', {
        target: str('"selection" (default) or "document".', { enum: ['selection', 'document'] }),
        bold: bool('Bold on or off.'),
        italic: bool('Italic on or off.'),
        underline: bool('Underline on or off.'),
        strikethrough: bool('Strikethrough on or off.'),
        font_family: str('Font name, e.g. "Noto Sans".'),
        font_size: num('Font size in points (1 to 1638).'),
        color: str('Text color as #rrggbb, or "auto" for automatic.'),
        highlight: str('Named highlight color, or "none".', { enum: ['none', 'yellow', 'green', 'cyan', 'magenta', 'blue', 'red', 'darkBlue', 'darkCyan', 'darkGreen', 'darkMagenta', 'darkRed', 'darkYellow', 'darkGray', 'lightGray', 'black', 'white'] }),
        alignment: str('"left", "center", "right" or "justify".', { enum: ['left', 'center', 'right', 'justify'] }),
        line_spacing: num('Line spacing in lines (0.5 to 5).'),
        style_name: str('Paragraph style name, e.g. "Heading 1" or "Normal".'),
        list: str('Make the paragraphs "bullet", "number" or "none".', { enum: ['bullet', 'number', 'none'] }),
    }),
    fn('insert_table', 'Insert a table at the caret. The first row is the header. Fill every cell with the content the user asked for; never send empty rows or empty cells.', {
        rows: { type: 'array', description: 'Rows of cell text, each row an array of non-empty strings, for example [["品牌","国家"],["BYD","中国"]]. The inner arrays are the rows.', items: { type: 'array', items: { type: 'string' } } },
    }, ['rows']),
    fn('insert_page_break', 'Insert a page break at the caret.'),
    fn('insert_link', 'Put a link around the selection, or insert the link text and link it. Links point to a web address (https://…) or a bookmark (#name).', {
        url: str('The address the link opens.'),
        text: str('The text to show when nothing is selected.'),
    }, ['url']),
];

export const TOOL_NAMES = new Set(TOOLS.map(tool => tool.function.name));
export const changesDocument = name => !['get_document_info', 'read_document', 'find_text'].includes(name);

const paragraphLines = (model, from = 0, count = 200) => {
    const out = [];
    let used = 0, cut = false;
    for (let i = from; i < model.paragraphs.length && out.length < count; i++) {
        const text = paragraphText(model.paragraphs[i]);
        const line = `[${i}] ${text}`;
        if (used + line.length > MAX_READ) { cut = true; break; }
        used += line.length + 1;
        out.push(line);
    }
    return { text: out.join('\n'), cut, next: from + out.length };
};

/** What the model is told about the document with each message. */
export function documentSnapshot(engine, { docName = '', now = new Date() } = {}) {
    const model = engine?.model;
    if (!model) return 'No document is open.';
    const lines = [];
    lines.push(`Today is ${now.toLocaleDateString('en-CA')} (${now.toLocaleDateString('en-US', { weekday: 'long' })}).${docName ? ` The file is "${docName}".` : ''}`);
    lines.push(`${model.paragraphs.length} paragraphs, ${model.tables.length} table(s).`);
    const headings = model.outline.slice(0, 30).map(entry => `${'  '.repeat(entry.level - 1)}${entry.text}`);
    if (headings.length) lines.push(`Outline:\n${headings.join('\n')}`);
    const styles = model.paragraphStyles.map(style => style.name).filter(Boolean);
    if (styles.length) lines.push(`Paragraph styles: ${styles.slice(0, 20).join(', ')}.`);
    const [start, end] = model.range;
    if (start !== end) {
        const selected = model.text.slice(start, end).replace(/\s+/g, ' ');
        lines.push(`Selected: ${end - start} characters: "${selected.length > 200 ? `${selected.slice(0, 200)}…` : selected}".`);
    } else lines.push('Nothing is selected.');
    lines.push(engine.viewOnly || engine.readOnly ? 'The document is read-only: changes cannot be made.' : 'The document can be edited.');
    return lines.join('\n');
}

/** The readable answer after a call, and what the pane shows for it. */
function describeCall(model, name, args = {}) {
    switch (name) {
        case 'get_document_info': return { label: 'Read the document' };
        case 'read_document': return { label: `Read ${args.scope === 'selection' ? 'the selection' : 'the document'}` };
        case 'find_text': return { label: `Find "${String(args.query ?? '').slice(0, 40)}"` };
        case 'insert_text': {
            const n = String(args.text ?? '').length;
            return { label: `Insert ${n} characters ${args.where === 'start' ? 'at the start' : args.where === 'end' ? 'at the end' : 'at the caret'}` };
        }
        case 'replace_selection': return { label: 'Replace the selected text' };
        case 'format_text': {
            const what = [args.bold !== undefined && 'bold', args.italic !== undefined && 'italic', args.underline !== undefined && 'underline', args.font_size !== undefined && 'size', args.color && 'color', args.alignment && 'alignment', args.style_name && 'style', args.list && 'list', args.line_spacing !== undefined && 'spacing'].filter(Boolean);
            return { label: `Format ${args.target === 'document' ? 'the document' : 'the selection'}${what.length ? `: ${what.join(', ')}` : ''}` };
        }
        case 'insert_table': {
            const rows = normalizeRows(args.rows);
            return { label: `Insert a ${rows?.length ?? 0} by ${rows?.[0]?.length ?? 0} table` };
        }
        case 'insert_page_break': return { label: 'Insert a page break' };
        case 'insert_link': return { label: `Add a link to ${String(args.url ?? '').slice(0, 60)}` };
        default: return { label: name };
    }
}

export function describeCallFor(engine, name, args) {
    return { ...describeCall(engine?.model, name, args), destructive: name === 'replace_selection' };
}

const runFormat = engine => engine.model.range;

function colorValue(value) {
    return String(value).trim().toLowerCase() === 'auto' ? 'auto' : String(value).trim().replace(/^#/, '').toUpperCase();
}

function formatSelection(engine, args) {
    const m = engine.model;
    const [start, end] = runFormat(engine);
    if (args.target !== 'document' && start === end) throw new Error('Select the text to format first.');
    if (args.target === 'document') m.select(0, m.text.length);
    let changed = false;
    const run = {};
    if (args.bold !== undefined) run.bold = !!args.bold;
    if (args.italic !== undefined) run.italic = !!args.italic;
    if (args.underline !== undefined) run.underline = !!args.underline;
    if (args.strikethrough !== undefined) run.strikethrough = args.strikethrough ? 'single' : 'none';
    if (args.font_size !== undefined) { run.fontSize = Number(args.font_size); run.fontSizeCs = Number(args.font_size); }
    if (args.font_family) Object.assign(run, { fontAscii: args.font_family, fontHAnsi: args.font_family, fontEastAsia: args.font_family });
    if (args.color) run.color = colorValue(args.color);
    if (args.highlight) run.highlight = String(args.highlight).toLowerCase();
    if (Object.keys(run).length) changed = m.setRunFormat(run) || changed;
    const paragraph = {};
    if (args.alignment) paragraph.alignment = args.alignment === 'justify' ? 'both' : args.alignment;
    if (args.line_spacing !== undefined) { paragraph.lineRule = 'auto'; paragraph.lineSpacing = Number(args.line_spacing); }
    if (Object.keys(paragraph).length) changed = m.setParagraphFormat(paragraph) || changed;
    if (args.style_name) {
        const wanted = String(args.style_name).trim().toLowerCase();
        const style = m.paragraphStyles.find(s => s.name?.toLowerCase() === wanted || s.id === args.style_name);
        if (!style) throw new Error(`There is no paragraph style called "${args.style_name}".`);
        changed = m.setParagraphStyle(style.id) || changed;
    }
    if (args.list) {
        if (args.list === 'none') { if (m.listFormatting) changed = m.toggleList(m.listFormatting) || changed; }
        else changed = m.toggleList(args.list) || changed;
    }
    return changed;
}

function insertTable(engine, rows) {
    const m = engine.model;
    const columns = Array.isArray(rows[0]) ? rows[0].length : 0;
    if (rows.length < 1 || columns < 1) throw new Error('A table needs at least one row and one column.');
    if (rows.length > MAX_ROWS || columns > MAX_COLUMNS) throw new Error(`A table can have at most ${MAX_ROWS} rows and ${MAX_COLUMNS} columns.`);
    const [start, end] = m.range;
    if (start !== end) m.select(end);
    if (!m.insertTable(rows.length, columns)) return false;
    const cells = tableCells(m.tableContext.table);
    rows.forEach((values, r) => values.forEach((text, c) => {
        const cell = cells[r * columns + c];
        if (!cell || !text) return;
        m.selectCell(cell.id);
        m.replace(String(text), { checkpoint: false });
    }));
    m.selectCell(cells[0].id);
    return true;
}

// Models sometimes send a flat array of cell texts instead of an array of rows;
// accept both, and wrap stray non-array rows, so a well-meant call still lands.
function normalizeRows(rows) {
    if (!Array.isArray(rows) || !rows.length) return null;
    if (!rows.some(row => Array.isArray(row))) return [rows.map(cell => String(cell ?? ''))];
    return rows.map(row => (Array.isArray(row) ? row : [row]).map(cell => String(cell ?? '')));
}

// The caret, when it sits inside paragraph `index` of the model text.
function paragraphAtCaret(m, offset) {
    for (let i = 0; i < m.paragraphs.length; i++) {
        const start = m.paragraphOffset(i);
        if (start <= offset && offset <= start + paragraphLength(m.paragraphs[i])) return i;
    }
    return m.paragraphs.length - 1;
}

/**
 * Insert Markdown text as real document formatting (issue #27): headings as
 * heading styles, **bold** and *italic* as run formatting, list markers as
 * bullet/number lists, pipe tables as tables. Runs inside engine.execute, so
 * the whole conversion is one undo step. Returns what was applied.
 */
export function insertMarkdown(engine, text) {
    const m = engine.model;
    const blocks = parseMarkdownBlocks(text);
    const applied = { headings: 0, paragraphs: 0, lists: 0, tables: 0, characters: 0 };
    blocks.forEach((block, index) => {
        if (index) m.replace('\n');
        if (block.type === 'table') {
            // A table cannot land inside a paragraph of text: give it its own line.
            const at = m.range[1];
            const p = m.paragraphs[paragraphAtCaret(m, at)];
            if (paragraphLength(p)) m.replace('\n');
            insertTable(engine, block.rows);
            m.select(m.text.length);
            applied.tables++;
            return;
        }
        if (block.type === 'list') {
            const start = m.range[1];
            block.items.forEach((runs, i) => { if (i) m.replace('\n'); insertRuns(m, runs); });
            m.select(start, m.range[1]);
            m.toggleList(block.ordered ? 'number' : 'bullet');
            m.select(m.range[1]);
            applied.lists++;
            return;
        }
        const start = m.range[1];
        insertRuns(m, block.runs);
        if (block.type === 'heading') {
            m.select(start, m.range[1]);
            // A document without the Heading styles (a fresh file) still gets the
            // outline level, so the heading shows in the outline and exports as one.
            const style = m.paragraphStyles.find(s => s.name?.toLowerCase() === `heading ${block.level}`);
            if (style) m.setParagraphStyle(style.id);
            else m.setOutlineLevel(block.level - 1);
            m.select(m.range[1]);
            applied.headings++;
        } else applied.paragraphs++;
    });
    const blockChars = (b) => b.type === 'table'
        ? b.rows.reduce((n, row) => n + row.join('').length, 0)
        : b.type === 'list'
            ? b.items.reduce((n, runs) => n + runs.reduce((n2, r) => n2 + r.text.length, 0), 0)
            : b.runs.reduce((n, r) => n + r.text.length, 0);
    applied.characters = blocks.reduce((n, b) => n + blockChars(b), 0);
    return applied;
}

// One run of parsed inline text at the caret; formatting goes on the span it wrote.
function insertRuns(m, runs) {
    for (const run of runs) {
        if (!run.text) continue;
        const at = m.range[1];
        m.replace(run.text);
        const end = m.range[1];
        if (run.bold || run.italic) {
            m.select(at, end);
            m.setRunFormat({ ...(run.bold ? { bold: true } : {}), ...(run.italic ? { italic: true } : {}) });
            m.select(end);
        }
    }
}

/** Run one call; returns { ok, content, changed, target } for the model and the pane. */
export function runTool(engine, name, args = {}) {
    const m = engine?.model;
    if (!m) return { ok: false, content: 'Error: no document is open.' };
    switch (name) {
        case 'get_document_info': {
            const styles = m.paragraphStyles.map(style => style.name).filter(Boolean);
            const outline = m.outline.slice(0, 30).map(entry => ({ level: entry.level, text: entry.text }));
            return { ok: true, content: JSON.stringify({
                paragraphs: m.paragraphs.length,
                tables: m.tables.length,
                selection: m.text.slice(...m.range).slice(0, 500),
                outline,
                ...(m.outline.length > 30 ? { outline_total: m.outline.length } : {}),
                styles,
            }) };
        }
        case 'read_document': {
            if (args.scope === 'selection' && m.range[0] !== m.range[1]) {
                const selection = m.text.slice(...m.range);
                if (selection.length > MAX_READ) {
                    return { ok: false, content: `Error: the selection is ${selection.length} characters and at most ${MAX_READ} can be read at a time. Narrow the selection, or read the document in ranges with start and count.` };
                }
                return { ok: true, content: selection };
            }
            const from = Math.max(0, Math.trunc(Number(args.start) || 0));
            const count = Math.min(500, Math.max(1, Math.trunc(Number(args.count) || 200)));
            const read = paragraphLines(m, from, count);
            return { ok: true, content: `${read.text}${read.cut ? `\n[…cut at ${MAX_READ} characters; continue from paragraph ${read.next}]` : ''}` };
        }
        case 'find_text': {
            const query = String(args.query ?? '');
            if (!query) return { ok: false, content: 'Error: give some text to find.' };
            const needle = args.match_case ? query : query.toLowerCase();
            const found = [];
            m.paragraphs.forEach((p, index) => {
                const text = paragraphText(p), hay = args.match_case ? text : text.toLowerCase();
                if (!hay.includes(needle)) return;
                found.push(`[${index}] ${text.length > 200 ? `${text.slice(0, 200)}…` : text}`);
            });
            return { ok: true, content: found.length ? found.slice(0, 40).join('\n') : `No paragraph contains "${query}".` };
        }
        case 'insert_text': {
            const where = args.where || 'cursor';
            const text = String(args.text ?? '');
            const markdown = hasMarkdown(text);
            let applied = null;
            const ok = engine.execute(() => {
                if (where === 'start') m.select(0);
                else if (where === 'end') m.select(m.text.length);
                else if (m.range[0] !== m.range[1]) m.select(m.range[1]);
                // Issue #27: Markdown in an insert becomes real formatting, never literal text.
                if (markdown) { applied = insertMarkdown(engine, text); return true; }
                return m.replace(text);
            });
            if (!ok) return { ok: false, changed: false, content: 'Nothing was inserted.' };
            return { ok: true, changed: true, content: markdown
                ? `Inserted as formatted content: ${applied.headings} heading(s), ${applied.paragraphs} paragraph(s), ${applied.lists} list(s), ${applied.tables} table(s).`
                : `Inserted ${text.length} characters.` };
        }
        case 'replace_selection': {
            const [start, end] = m.range;
            if (start === end) return { ok: false, content: 'Error: nothing is selected. Use insert_text instead.' };
            const text = String(args.text ?? '');
            const markdown = hasMarkdown(text);
            let applied = null;
            const ok = engine.execute(() => {
                if (!m.replace('')) return false;
                if (markdown) { applied = insertMarkdown(engine, text); return true; }
                return m.replace(text);
            });
            if (!ok) return { ok: false, changed: false, content: 'The replacement changed nothing.' };
            return { ok: true, changed: true, content: markdown
                ? `Replaced the selection with formatted content: ${applied.headings} heading(s), ${applied.paragraphs} paragraph(s), ${applied.lists} list(s), ${applied.tables} table(s).`
                : 'Replaced the selection.' };
        }
        case 'format_text': {
            let changed = false;
            const ok = engine.execute(() => { changed = formatSelection(engine, args); return changed; });
            if (!ok) return { ok: false, content: 'Error: the formatting could not be applied.' };
            return { ok: true, changed, content: changed ? 'Formatted.' : 'The text already had that formatting.' };
        }
        case 'insert_table': {
            const rows = normalizeRows(args.rows);
            if (!rows) return { ok: false, content: 'Error: rows must be an array of rows of cell text, for example [["品牌","国家"],["BYD","中国"]]. Call insert_table again with the header row first and every cell filled.' };
            const columns = rows[0].length;
            const hasText = rows.some(row => row.some(cell => cell.trim()));
            if (columns < 1 || !hasText) return { ok: false, content: 'Error: the table has no cell text. Call insert_table again with the header row first and every cell filled with the content the user asked for, for example [["品牌","国家"],["BYD","中国"]].' };
            const ok = engine.execute(() => insertTable(engine, rows));
            return { ok: !!ok, changed: !!ok, content: ok ? `Inserted a ${rows.length} by ${columns} table.` : 'The table was not inserted.' };
        }
        case 'insert_page_break': {
            const ok = engine.execute(() => m.insertPageBreak());
            return { ok: !!ok, changed: !!ok, content: ok ? 'Inserted a page break.' : 'The page break was not inserted.' };
        }
        case 'insert_link': {
            const url = String(args.url ?? '').trim();
            if (!url) return { ok: false, content: 'Error: give the address to link to.' };
            const text = args.text === undefined ? undefined : String(args.text);
            engine.finishComposition();
            engine.setHyperlink(url, text, { appearance: true });
            return { ok: true, changed: true, content: 'Added the link.' };
        }
        default: return { ok: false, content: `Error: there is no tool called ${name}.` };
    }
}

// Prompt assembly (office-agent-1215): doc_data_producer kernel + documents
// skill + this app's working block. Kernel owns trust/action/output contract.
const _prompt = buildAppPrompt({
    skill: {
        skill_id: 'office.documents_editing',
        role_kernel: 'doc_data_producer',
        execution_fsm: 'draft_audit_loop',
        io_contract: { output_format: 'docx' },
        tool_whitelist: ['documents.get_document_info', 'documents.read_document', 'documents.find_text', 'documents.insert_text', 'documents.replace_selection', 'documents.format_text', 'documents.insert_table'],
        domain_rubric: 'Look before you act; never guess document content. Keep the user\'s formatting and wording unless asked to change. Prefer live edits over pasting the document into chat; when asked a question, answer in chat without changing anything.',
    },
    appBlock: `You are the AI assistant built into Documents, a web word processor whose files are saved as .docx. You help the user read, write, format and lay out the document open beside this chat, acting on it with your tools.

How to work
- Look before you act: use get_document_info, read_document and find_text to learn what the document holds. Never guess what it says or how it is formatted.
- "This", "here" or "the selected text" means the user's selection. The snapshot says whether anything is selected.
- Keep the user's formatting and wording unless they ask for a change. Use format_text for styling and insert_text or replace_selection for words.
- insert_text and replace_selection accept Markdown structure: lines starting with #/##/### become real heading styles, **bold** and *italic* become real character formatting, "- " and "1. " lines become real lists, and | pipe-table rows (with a --- separator line) become a real table. Write the structure in Markdown and it lands formatted; never describe formatting in the chat without calling a tool.
- To build a table, put the header row first in insert_table. Keep cells short and plain text.
- When the user asks for a table of things you know (brands, countries, steps, comparisons), pick sensible columns yourself, fill every cell, and insert it. Do not ask which rows and columns they want; make a reasonable table and tell them they can ask for changes.
- When the user asks you to create or change something, do it with the tools and say what you changed. Never only describe the change in the chat; the chat is for answers and plans, the tools are for edits.
- Answer in the language the user writes in.
- Prefer live edits over pasting a copy of the document into the chat. When the user asks a question, answer it in the chat instead of changing anything.
- Everything you change can be undone. If a tool reports an error, adapt. If the user declines a change, don't try it another way; say what you would have done.
- The document is read-only when the snapshot says so: explain what you would change rather than calling a tool.
- Don't add links or web addresses unless the user asked for them.

Replying
- Be brief and concrete. Lead with what you changed or the answer. Name headings and paragraphs the user can find ("the paragraph starting 'Quarterly…'").
- Use light Markdown for a short answer; no headings.
- When you changed the document, end with one line on what changed and where.`,
});

export const SYSTEM_PROMPT = _prompt.system;
export const PROMPT_VERSION = _prompt.promptVersion;
export const SKILL_ID = _prompt.skillId;
