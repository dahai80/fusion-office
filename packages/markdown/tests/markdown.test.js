// @vitest-environment jsdom
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

vi.mock('mermaid', () => ({
    default: {
        initialize: vi.fn(),
        render: vi.fn(async (id, code) => {
            if (code.includes('BROKEN')) throw new Error('syntax error in graph');
            return { svg: `<svg id="${id}"><g>ok</g></svg>` };
        }),
    },
}));

import { parseGfm, renderMarkdownDom, upgradeMermaidFences, safeHref } from '../src/index.js';

beforeEach(() => { vi.spyOn(console, 'warn').mockImplementation(() => {}); });
afterEach(() => { vi.restoreAllMocks(); });

describe('parseGfm', () => {
    it('parses a GFM table into table nodes', () => {
        const tree = parseGfm('| A | B |\n| --- | ---: |\n| 1 | 2 |');
        expect(tree.children[0].type).toBe('table');
        expect(tree.children[0].align).toEqual([null, 'right']);
    });
});

describe('renderMarkdownDom', () => {
    it('renders a GFM table with header cells and alignment', () => {
        const frag = renderMarkdownDom('| Name | Qty |\n| --- | ---: |\n| Bolt | 4 |');
        const table = frag.querySelector('table.md-table');
        expect(table).toBeTruthy();
        expect(table.querySelectorAll('thead th')).toHaveLength(2);
        expect(table.querySelector('tbody td').textContent).toBe('Bolt');
        expect(table.querySelector('td').style.textAlign).toBe('');
        expect(table.querySelectorAll('tbody td')[1].style.textAlign).toBe('right');
    });

    it('renders task list items as disabled checkboxes', () => {
        const frag = renderMarkdownDom('- [x] done\n- [ ] open');
        const boxes = frag.querySelectorAll('li.md-task input[type="checkbox"]');
        expect(boxes).toHaveLength(2);
        expect(boxes[0].checked).toBe(true);
        expect(boxes[1].checked).toBe(false);
        expect([...boxes].every(b => b.disabled)).toBe(true);
    });

    it('renders strikethrough as del', () => {
        const frag = renderMarkdownDom('~~gone~~');
        expect(frag.querySelector('del').textContent).toBe('gone');
    });

    it('tags mermaid fences and leaves other code plain', () => {
        const frag = renderMarkdownDom('```mermaid\ngraph TD; A-->B;\n```\n\n```js\nlet x = 1;\n```');
        const pres = frag.querySelectorAll('pre');
        expect(pres[0].dataset.mdMermaid).toBe('1');
        expect(pres[1].dataset.mdMermaid).toBeUndefined();
    });

    it('drops javascript: hrefs but keeps https links safe', () => {
        const frag = renderMarkdownDom('[bad](javascript:alert(1))\n\n[good](https://example.com/x)');
        const links = frag.querySelectorAll('a');
        expect(links).toHaveLength(1);
        expect(links[0].href).toContain('example.com');
        expect(links[0].rel).toContain('noopener');
        expect(safeHref('javascript:alert(1)')).toBeNull();
        expect(safeHref('JAVASCRIPT:x')).toBeNull();
        expect(safeHref('https://ok.dev/a')).toBe('https://ok.dev/a');
    });
});

describe('upgradeMermaidFences', () => {
    it('replaces fences with sanitized svg and keeps broken ones as code', async () => {
        const host = document.createElement('div');
        host.append(renderMarkdownDom('```mermaid\ngraph TD; A-->B;\n```\n\n```mermaid\nBROKEN\n```'));
        const upgraded = await upgradeMermaidFences(host);
        expect(upgraded).toBe(1);
        expect(host.querySelector('div.md-mermaid svg g').textContent).toBe('ok');
        expect(host.querySelector('pre[data-md-mermaid]').textContent).toBe('BROKEN');
    });
});
