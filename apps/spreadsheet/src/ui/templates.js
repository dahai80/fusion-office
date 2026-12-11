/**
 * Template picker: a grid of starting points (blank, budget, invoice, ...).
 * Picking one opens a new, unsaved document built from it.
 */

import { el } from './dom.js';
import { icon } from './icons.js';
import { openModal } from './modal.js';
import { toast } from './toast.js';
import { TEMPLATES } from '../core/templates.js';
import { templateThumbnail } from './template-thumbnail.js';
import { listCustomTemplates, getDefaultTemplate, setDefaultTemplate } from '../core/customtemplates.js';

export function openTemplatePicker({ onPick }) {
  const cards = TEMPLATES.map((t) => el('button.template-card', {
    type: 'button', dataset: { template: t.id },
    onclick: () => { modal.close(); onPick(t.id); },
  },
    el('span.template-thumb', { 'aria-hidden': 'true' }, templateThumbnail(t.id) || el('span.template-icon', { html: icon(t.icon, 22) })),
    el('span.template-name', {}, t.name),
    el('span.template-desc', {}, t.description)));
  // A group, not a list: the cards are buttons, and a list of buttons reads as a list of nothing.
  const content = el('div.template-grid', { role: 'group', 'aria-label': 'Templates' }, ...cards);
  // The user's own templates fill in below the built-ins once the folder
  // listing returns; each carries a set-default toggle next to its open button.
  const mineSection = el('div', { hidden: true });
  content.append(mineSection);
  const modal = openModal({ title: 'New from template', content, wide: true });
  cards[0]?.focus();
  listCustomTemplates().then((mine) => {
    if (!modal.panel.isConnected || !mine.length) return;
    const render = () => {
      const current = getDefaultTemplate();
      mineSection.replaceChildren(
        el('h3', {}, 'My templates'),
        ...mine.map((t) => el('div.custom-template-row', { role: 'group', 'aria-label': `Template ${t.name}` },
          el('button.template-card', { type: 'button', onclick: () => { modal.close(); onPick(t.id); } },
            el('span.template-icon', { html: icon('sheet', 22) }),
            el('span.template-name', {}, current === t.id ? `★ ${t.name}` : t.name),
            el('span.template-desc', {}, 'From Spreadsheets/Templates')),
          el('button.btn.btn-ghost.btn-sm', { type: 'button', 'aria-label': current === t.id ? `Unset default template ${t.name}` : `Set ${t.name} as default template`, onclick: () => {
            const isDefault = getDefaultTemplate() === t.id;
            setDefaultTemplate(isDefault ? null : t.id);
            toast(isDefault ? 'Default template unset' : `"${t.name}" is now the default template`, { icon: isDefault ? 'settings' : 'check' });
            render();
          } }, current === t.id ? '★ Default' : 'Set default'))));
      mineSection.hidden = false;
    };
    render();
  }).catch(() => { /* the picker keeps working without the folder listing */ });
  return modal;
}
