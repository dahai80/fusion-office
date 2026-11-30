/**
 * Color palettes and the swatch popover used for text color and highlight.
 * Colors are plain hex so they round-trip into DOCX unchanged; the first row
 * is grayscale, the rest are theme colors and highlighter tones.
 */

import { COLOR_NAMES, NAMED_HIGHLIGHTS } from '../tokens/colors.js';

import { el } from './dom.js';
import { closeMenu, openMenu } from './menu.js';

export { TEXT_COLORS, HIGHLIGHT_COLORS, COLOR_NAMES } from '../tokens/colors.js';

export function normalizeHex(value) {
  if (typeof value !== 'string') return null;
  const v = value.trim().toLowerCase();
  if (Object.hasOwn(NAMED_HIGHLIGHTS, v)) return NAMED_HIGHLIGHTS[v];
  if (/^#[0-9a-f]{6}$/.test(v)) return v;
  if (/^[0-9a-f]{6}$/.test(v)) return `#${v}`;
  if (/^#[0-9a-f]{3}$/.test(v)) return `#${v[1]}${v[1]}${v[2]}${v[2]}${v[3]}${v[3]}`;
  const rgb = /^rgba?\(\s*(\d+),\s*(\d+),\s*(\d+)(?:,\s*(1(?:\.0+)?))?\s*\)$/.exec(v);
  if (rgb && rgb.slice(1, 4).every((n) => Number(n) <= 255)) {
    return `#${rgb.slice(1, 4).map((n) => Number(n).toString(16).padStart(2, '0')).join('')}`;
  }
  return null;
}

/**
 * openColorMenu({ anchor, colors, current, onPick, label, noneLabel })
 * `onPick(hex)` receives '#rrggbb', or null for "none / automatic".
 */
export function openColorMenu({ anchor, x = null, y = null, colors, current = null, onPick, label = 'Color', noneLabel = 'Automatic', focusFirst = true }) {
  const cur = normalizeHex(current);
  // A pick is the end of the matter: it closes every menu on the way here, not only this one.
  const close = () => closeMenu();
  const swatch = (hex) => el('button.swatch', {
    type: 'button', tabindex: -1,
    style: { background: hex },
    'aria-label': COLOR_NAMES[hex] || hex,
    'aria-pressed': String(cur === hex),
    title: COLOR_NAMES[hex] || hex,
    onclick: () => { if (grid.isConnected) { close(); onPick(hex); } },
  });
  const grid = el('div.menu-custom-grid', { role: 'group', 'aria-label': label, dataset: { columns: '8' } }, colors.map(swatch));
  const none = el('button.menu-item', {
    type: 'button', role: 'menuitem', tabindex: -1,
    onclick: () => { if (none.isConnected) { close(); onPick(null); } },
  }, el('span.swatch.swatch-none', { 'aria-hidden': 'true', style: { width: '18px', height: '18px', borderRadius: '5px' } }), el('span.menu-label', {}, noneLabel));
  // Native pickers may emit change for every adjustment and move focus to a
  // separate window. Keep a draft until Apply so the picker is not detached
  // halfway through a choice, and Escape never applies a late change event.
  const hexInput = el('input.input.color-hex', {
    type: 'text', value: cur || '#000000', 'aria-label': `Custom ${label.toLowerCase()} hex value`,
    spellcheck: false, autocomplete: 'off', maxlength: 7,
    oninput: () => {
      const hex = normalizeHex(hexInput.value);
      hexInput.setCustomValidity(hex ? '' : 'Enter a hex color, such as #123456');
      if (hex) colorInput.value = hex;
    },
  });
  const updateDraft = () => { hexInput.value = colorInput.value; hexInput.setCustomValidity(''); };
  const colorInput = el('input.color-input', {
    type: 'color', value: cur || '#000000', 'aria-label': `Custom ${label.toLowerCase()}`,
    oninput: updateDraft, onchange: updateDraft,
  });
  const custom = el('form.menu-custom-color', {
    'aria-label': `Custom ${label.toLowerCase()}`,
    onsubmit: (e) => {
      e.preventDefault();
      const hex = normalizeHex(hexInput.value);
      if (!hex || !custom.isConnected) return;
      close();
      onPick(hex);
    },
  }, el('span.menu-label', {}, 'Custom'), colorInput, hexInput, el('button.btn.btn-outline.btn-sm', { type: 'submit' }, 'Apply'));
  return openMenu({ anchor, x, y, label, items: [{ custom: grid }, { separator: true }, { custom: none }, { custom }], minWidth: 288, closeOnWindowBlur: false, focusFirst });
}
