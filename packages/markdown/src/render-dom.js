import { parseGfm } from './parse.js';
import { safeHref } from './safe-href.js';

// mdast -> DOM rendering without innerHTML anywhere. Unknown node types are
// skipped with a warning instead of guessing a representation.
const el = (tag, className) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    return node;
};

const inlineNodes = (nodes, parent) => {
    for (const node of nodes) parent.append(inlineNode(node, parent));
    return parent;
};

function inlineNode(node) {
    switch (node.type) {
        case 'text': return document.createTextNode(node.value);
        case 'emphasis': return inlineNodes(node.children, el('em'));
        case 'strong': return inlineNodes(node.children, el('strong'));
        case 'delete': return inlineNodes(node.children, el('del'));
        case 'inlineCode': {
            const code = el('code', 'md-code');
            code.textContent = node.value;
            return code;
        }
        case 'break': return el('br');
        case 'link': {
            const href = safeHref(node.url);
            if (!href) return inlineNodes(node.children, el('span'));
            const a = el('a', 'md-a');
            a.href = href;
            a.target = '_blank';
            a.rel = 'noopener noreferrer nofollow ugc';
            return inlineNodes(node.children, a);
        }
        case 'image': {
            const href = safeHref(node.url);
            if (!href) return document.createTextNode(node.alt || '');
            const img = el('img', 'md-img');
            img.src = href;
            img.alt = node.alt || '';
            img.loading = 'lazy';
            return img;
        }
        case 'html': return document.createTextNode(node.value);
        default:
            console.warn('[markdown] unhandled inline node:', node.type);
            return document.createTextNode('');
    }
}

function blockNode(node) {
    switch (node.type) {
        case 'heading': {
            const h = el(`h${Math.min(6, Math.max(1, node.depth))}`, 'md-h');
            return inlineNodes(node.children, h);
        }
        case 'paragraph': {
            const p = el('p', 'md-p');
            return inlineNodes(node.children, p);
        }
        case 'blockquote': {
            const q = el('blockquote', 'md-quote');
            for (const child of node.children) q.append(blockNode(child));
            return q;
        }
        case 'list': {
            const list = el(node.ordered ? 'ol' : 'ul', 'md-list');
            if (node.ordered && node.start != null) list.start = node.start;
            for (const item of node.children) list.append(listItemNode(item));
            return list;
        }
        case 'code': {
            const pre = el('pre', 'md-pre');
            const code = el('code');
            code.textContent = node.value;
            pre.append(code);
            if ((node.lang || '').trim().toLowerCase() === 'mermaid') {
                pre.dataset.mdMermaid = '1';
                pre.dataset.mdMermaidLang = node.lang;
            }
            return pre;
        }
        case 'thematicBreak': return el('hr', 'md-hr');
        case 'table': return tableNode(node);
        case 'html': {
            const p = el('p', 'md-p');
            p.textContent = node.value;
            return p;
        }
        default:
            console.warn('[markdown] unhandled block node:', node.type);
            return document.createTextNode('');
    }
}

function listItemNode(node) {
    const li = el('li');
    const box = el('div', 'md-li');
    if (node.checked === true || node.checked === false) {
        li.classList.add('md-task');
        const check = el('input', 'md-task-check');
        check.type = 'checkbox';
        check.checked = node.checked;
        check.disabled = true;
        box.append(check);
    }
    for (const child of node.children) {
        const rendered = blockNode(child);
        if (rendered.nodeType === 1 && rendered.classList.contains('md-p')) {
            rendered.classList.remove('md-p');
            box.append(...rendered.childNodes);
        } else {
            box.append(rendered);
        }
    }
    li.append(box);
    return li;
}

function tableNode(node) {
    const table = el('table', 'md-table');
    const [head, ...body] = node.children;
    const thead = el('thead');
    const headRow = el('tr');
    head.children.forEach((cell, i) => headRow.append(cellNode(cell, 'th', node.align, i)));
    thead.append(headRow);
    table.append(thead);
    if (body.length) {
        const tbody = el('tbody');
        for (const row of body) {
            const tr = el('tr');
            row.children.forEach((cell, i) => tr.append(cellNode(cell, 'td', node.align, i)));
            tbody.append(tr);
        }
        table.append(tbody);
    }
    return table;
}

function cellNode(cell, tag, align, index) {
    const td = el(tag, 'md-cell');
    if (align && align[index]) td.style.textAlign = align[index];
    return inlineNodes(cell.children, td);
}

export function renderMarkdownDom(text) {
    const tree = parseGfm(text);
    const frag = document.createDocumentFragment();
    for (const child of tree.children) frag.append(blockNode(child));
    return frag;
}
