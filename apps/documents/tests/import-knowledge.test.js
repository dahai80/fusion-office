import { beforeAll, afterAll, it, expect } from 'vitest';
import { JSDOM } from 'jsdom';
import { createDocx, WRITING_STYLES } from '../src/engine/docx.js';
import { TextDocument, paragraph } from '../src/engine/model.js';
import { linearToOmml, ommlToLinear } from '../src/engine/math-linear.js';
import { fenceMermaid, sanitizeSvg } from '../src/lib/import-mermaid.js';
import { importMermaid } from '../src/lib/import-mermaid.js';
import { importMath } from '../src/lib/import-math.js';
import { documentMarkdown, documentPlainText } from '../src/lib/document-export.js';

let dom;
beforeAll(() => { dom = new JSDOM(); globalThis.DOMParser = dom.window.DOMParser; globalThis.XMLSerializer = dom.window.XMLSerializer; });
afterAll(() => dom.window.close());

const newDoc = () => {
    const pkg = createDocx([paragraph()], undefined, undefined, undefined, [], {}, WRITING_STYLES);
    return new TextDocument(pkg.paragraphs, pkg.pageSettings, pkg.numbering, pkg.styles, pkg.tables, pkg.assets);
};

it('swaps mermaid fences for plain markers that survive the paste', () => {
    const fenced = fenceMermaid('intro\n```mermaid\ngraph TD; A-->B;\n```\ntail');
    expect(fenced.diagrams).toEqual(['graph TD; A-->B;']);
    expect(fenced.text).toContain('MERMAIDBLOCK0MERMAID');
    expect(fenced.text).not.toContain('```');
    // Multiple blocks keep their order; empty blocks stay untouched.
    const two = fenceMermaid('```mermaid\na\n```\n```mermaid\n\n```\n```mermaid\nb\n```');
    expect(two.diagrams).toEqual(['a', 'b']);
    expect(two.text).toContain('MERMAIDBLOCK0MERMAID');
    expect(two.text).toContain('MERMAIDBLOCK1MERMAID');
    expect(two.text).toContain('```mermaid\n\n```');
});

it('caps the number of imported diagrams at 50', () => {
    const source = Array.from({ length: 51 }, (_, i) => `\`\`\`mermaid\nd${i}\n\`\`\``).join('\n');
    const fenced = fenceMermaid(source);
    expect(fenced.diagrams).toHaveLength(50);
    expect(fenced.text).toContain('```mermaid\nd50\n```');
});

it('resolves svg variables and drops scriptable attributes', () => {
    const svg = sanitizeSvg('<svg xmlns="http://www.w3.org/2000/svg" style="--ink:#123456" width="10" height="10">'
        + '<rect fill="var(--ink)" style="stroke:red" data-x="1" aria-label="a" onclick="x()"/></svg>');
    expect(svg).toContain('fill="#123456"');
    expect(svg).not.toContain('var(');
    expect(svg).not.toContain('style=');
    expect(svg).not.toContain('data-x');
    expect(svg).not.toContain('aria-label');
    expect(svg).not.toContain('onclick');
});

it('imports inline and display math spans as Office Math objects', () => {
    const doc = newDoc();
    doc.replace('Mass: $$E=mc^2$$ done');
    expect(importMath(doc)).toBe(1);
    // The display equation takes its own paragraph between the surrounding text.
    expect(doc.paragraphs).toHaveLength(3);
    const math = doc.paragraphs[1].runs.find(r => r.math);
    expect(math.math.text).toBe(ommlToLinear(math.math.xml));

    const inline = newDoc();
    inline.replace('x = $a+b$ plus');
    expect(importMath(inline)).toBe(1);
    expect(inline.paragraphs[0].runs.find(r => r.math)).toBeTruthy();
});

it('leaves currency amounts and unterminated spans as text', () => {
    const doc = newDoc();
    doc.replace('$5 and $6 cost $$ and $10 total');
    expect(importMath(doc)).toBe(0);
    expect(doc.text).toBe('$5 and $6 cost $$ and $10 total');
});

it('exports math back to markdown spans and plain linear text', () => {
    const doc = newDoc();
    doc.replace('Mass: $$E=mc^2$$ done');
    importMath(doc);
    const md = documentMarkdown(doc);
    expect(md).toContain('$$E=mc^2$$');
    expect(md).not.toContain('\\E');
    const plain = newDoc();
    plain.replace('Area: .');
    plain.select(6);
    const xml = linearToOmml('A = πr^2');
    plain.insertMathRun({ xml, text: ommlToLinear(xml) });
    expect(documentPlainText(plain)).toContain('A=πr^2');
});

it('writes diagram pictures back as mermaid fences via their alt text', () => {
    // The diagram run sits in its own paragraph, so the exported fence starts a line.
    const doc = newDoc();
    doc.replace('Diagram:\n');
    doc.paragraphs[1].runs.push({
        text: '\ufffc',
        image: { id: 1, name: 'Picture 1', assetId: 'mermaid-0', alt: 'mermaid\ngraph TD; A-->B;', width: 100, height: 60 },
    });
    doc.paragraphs[0].runs.push({
        text: '\ufffc',
        image: { id: 2, name: 'Picture 2', assetId: 'pic-1', alt: 'A photo', width: 10, height: 10 },
    });
    const md = documentMarkdown(doc);
    expect(md).toContain('```mermaid\ngraph TD; A-->B;\n```');
    expect(md).not.toContain('```mermaid\nA photo');
    // The exported fence re-imports through the same pre-pass.
    expect(fenceMermaid(md).diagrams).toEqual(['graph TD; A-->B;']);
});

it('keeps markers as text when no diagrams were fenced', async () => {
    const doc = newDoc();
    doc.replace('MERMAIDBLOCK0MERMAID');
    const engine = { model: doc, images: new Map(), execute() { throw new Error('not used'); } };
    expect(await importMermaid(engine, [])).toBe(0);
    expect(doc.text).toContain('MERMAIDBLOCK0MERMAID');
});
