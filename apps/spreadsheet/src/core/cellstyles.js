import { C_0b6b3a, C_1a5fd0, C_1f3b73, C_4a8dff, C_8a5a00, C_8fb8ff, C_9a4d00, C_9c1c1c, C_bfbfbf, C_c22a2a, C_c3c2b7, C_d8f3dc, C_f2f1ee, C_ffd6d6, C_fff1c2, C_fff2cc, C_fff9db } from '../tokens/colors.js';
/**
 * Cell style presets: one click gives a heading, a total row, an input cell, or a good/bad/neutral flag a
 * consistent look. Each preset is a style patch (see Workbook.applyStyle)
 * plus optional border strokes.
 */

export const CELL_STYLES = [
  { key: 'normal', label: 'Normal', patch: { bold: null, italic: null, underline: null, strike: null, color: null, bg: null, size: null, bt: null, bb: null, bl: null, br: null, bc: null, bs: null }, borders: [{ kind: 'none' }] },
  { key: 'title', label: 'Title', patch: { bold: true, size: 20, color: null, bg: null } },
  { key: 'heading', label: 'Heading', patch: { bold: true, size: 15, color: C_1f3b73 }, borders: [{ kind: 'bottom', style: 'medium', color: C_4a8dff }] },
  { key: 'subheading', label: 'Subheading', patch: { bold: true, size: 13, color: C_1f3b73 }, borders: [{ kind: 'bottom', style: 'thin', color: C_8fb8ff }] },
  { key: 'total', label: 'Total', patch: { bold: true }, borders: [{ kind: 'top', style: 'thin', color: C_4a8dff }, { kind: 'bottom', style: 'double', color: C_4a8dff }] },
  { key: 'input', label: 'Input', patch: { color: C_1a5fd0, bg: C_fff9db }, borders: [{ kind: 'outer', style: 'thin', color: C_c3c2b7 }] },
  { key: 'calc', label: 'Calculation', patch: { bold: true, color: C_9a4d00, bg: C_f2f1ee }, borders: [{ kind: 'outer', style: 'thin', color: C_c3c2b7 }] },
  { key: 'good', label: 'Good', patch: { color: C_0b6b3a, bg: C_d8f3dc } },
  { key: 'bad', label: 'Bad', patch: { color: C_9c1c1c, bg: C_ffd6d6 } },
  { key: 'neutral', label: 'Neutral', patch: { color: C_8a5a00, bg: C_fff1c2 } },
  { key: 'note', label: 'Note', patch: { bg: C_fff2cc }, borders: [{ kind: 'outer', style: 'thin', color: C_bfbfbf }] },
  { key: 'warning', label: 'Warning text', patch: { color: C_c22a2a } },
];

export function cellStyle(key) {
  return CELL_STYLES.find((s) => s.key === key) || null;
}
