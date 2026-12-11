import { beforeAll, describe, it, expect } from 'vitest';
import { JSDOM } from 'jsdom';
import { strFromU8 } from 'fflate';
import { createDocx, WRITING_STYLES, BASIC_STYLES } from '../src/engine/docx.js';
import { paragraph } from '../src/engine/model.js';

beforeAll(() => { const window = new JSDOM('').window; globalThis.DOMParser = window.DOMParser; globalThis.XMLSerializer = window.XMLSerializer; });

// Issue #117 F2: a default new document carries the Fusion master tokens —
// CJK runs name PingFang SC, body ink #0F172A, Heading 1 the primary blue,
// so the exported styles.xml is no longer token-less.
describe('default document styles carry the Fusion master tokens', () => {
  it('WRITING_STYLES names an eastAsia font, inks Normal, and colors the headings', () => {
    expect(WRITING_STYLES).toContain('w:eastAsia="PingFang SC"');
    expect(WRITING_STYLES).toContain('<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:rPr><w:color w:val="0F172A"/></w:rPr>');
    expect(WRITING_STYLES).toContain('<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="Heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="240" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="0071E3"/><w:sz w:val="40"/></w:rPr>');
    expect(WRITING_STYLES).toContain('<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="Heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="180" w:after="90"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:color w:val="0F172A"/><w:sz w:val="32"/></w:rPr>');
  });

  it('BASIC_STYLES carries the same tokens', () => {
    expect(BASIC_STYLES).toContain('w:eastAsia="PingFang SC"');
    expect(BASIC_STYLES).toContain('<w:color w:val="0F172A"/>');
    expect(BASIC_STYLES).toContain('<w:color w:val="0071E3"/>');
  });

  it('a blank document exported with WRITING_STYLES ships those styles in styles.xml', () => {
    // createDocx takes the styles XML as its last argument — the same seam
    // editor.js uses for blank documents (editor.js:1534).
    const pkg = createDocx([paragraph()], undefined, undefined, undefined, [], {}, WRITING_STYLES);
    const styles = strFromU8(pkg.parts['word/styles.xml']);
    expect(styles).toContain('w:eastAsia="PingFang SC"');
    expect(styles).toContain('<w:color w:val="0071E3"/>');
    expect(styles).toContain('<w:color w:val="0F172A"/>');
  });
});
