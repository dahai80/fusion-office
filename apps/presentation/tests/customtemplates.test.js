// @vitest-environment jsdom
import { afterEach, describe, it, expect, vi } from 'vitest';

vi.mock('../src/cloud.js', async (importOriginal) => ({
  ...await importOriginal(),
  FOLDER: 'Presentations',
  listFolder: async (path) => path === 'Presentations/Templates'
    ? [
        { name: 'Zeta.pptx', path: 'Presentations/Templates/Zeta.pptx', modified: 5 },
        { name: 'notes.txt', path: 'Presentations/Templates/notes.txt' },
        { name: 'Sub', path: 'Presentations/Templates/Sub', is_dir: true },
        { name: 'alpha 2.pptx', path: 'Presentations/Templates/alpha 2.pptx', modified: 9 },
        { name: 'alpha 10.pptx', path: 'Presentations/Templates/alpha 10.pptx' },
      ]
    : [],
}));

import { customTemplateId, customTemplatePath, customTemplatesFrom, listCustomTemplates, getDefaultTemplate, setDefaultTemplate, TEMPLATE_FOLDER } from '../src/customtemplates.js';

afterEach(() => { localStorage.removeItem('presentation:templateDefault'); });

describe('custom templates', () => {
  it('round-trips ids and tells them from anything else', () => {
    const id = customTemplateId('Presentations/Templates/Pitch.pptx');
    expect(id).toBe('file:Presentations/Templates/Pitch.pptx');
    expect(customTemplatePath(id)).toBe('Presentations/Templates/Pitch.pptx');
    expect(customTemplatePath('story')).toBeNull();
    expect(customTemplatePath(null)).toBeNull();
    expect(TEMPLATE_FOLDER).toBe('Presentations/Templates');
  });

  it('keeps only deck files of a folder listing, A to Z', () => {
    const list = customTemplatesFrom([
      { name: 'Zeta.pptx', path: 'Presentations/Templates/Zeta.pptx', modified: 5 },
      { name: 'notes.txt', path: 'Presentations/Templates/notes.txt' },
      { name: 'Sub', path: 'Presentations/Templates/Sub', is_dir: true },
      { name: 'alpha 2.pptx', path: 'Presentations/Templates/alpha 2.pptx', modified: 9 },
      { name: 'alpha 10.pptx', path: 'Presentations/Templates/alpha 10.pptx' },
    ]);
    expect(list.map((t) => t.name)).toEqual(['alpha 2', 'alpha 10', 'Zeta']);
    expect(list[2]).toEqual({ id: 'file:Presentations/Templates/Zeta.pptx', name: 'Zeta', path: 'Presentations/Templates/Zeta.pptx', modified: 5 });
    expect(customTemplatesFrom(null)).toEqual([]);
  });

  it('lists the templates through the cloud folder read', async () => {
    const list = await listCustomTemplates();
    expect(list.map((t) => t.name)).toEqual(['alpha 2', 'alpha 10', 'Zeta']);
  });

  it('opens only a .pptx or .potx file inside the Templates folder', () => {
    expect(customTemplatePath('file:Presentations/Templates/Pitch.pptx')).toBe('Presentations/Templates/Pitch.pptx');
    expect(customTemplatePath('file:Presentations/Templates/Pitch.potx')).toBe('Presentations/Templates/Pitch.potx');
    for (const outside of ['file:/etc/passwd', 'file:Presentations/Deck.pptx', 'file:Presentations/Templates/../Deck.pptx', 'file:Presentations/Templates/notes.txt', 'file:', 'story']) {
      expect(customTemplatePath(outside)).toBeNull();
    }
  });
});

describe('default template', () => {
  it('stores a valid custom id and refuses anything else', () => {
    setDefaultTemplate('file:Presentations/Templates/Pitch.pptx');
    expect(getDefaultTemplate()).toBe('file:Presentations/Templates/Pitch.pptx');
    setDefaultTemplate('story');
    expect(getDefaultTemplate()).toBeNull();
    setDefaultTemplate('file:/etc/passwd');
    expect(getDefaultTemplate()).toBeNull();
    setDefaultTemplate(null);
    expect(getDefaultTemplate()).toBeNull();
  });
});
