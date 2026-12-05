/**
 * The app's colour tokens: every palette value lives here, named once.
 * This is the single file allowed to spell hex values out — lib code and
 * tests import the names, so a palette change touches this file only.
 */

export const WHITE = '#ffffff';
/** Annotation ink (text markup + pencil): the pre-#79 near-black. Referenced
 * as toolColors.mark in editor.js — a missing name here threw
 * "INK is not defined" and left the sample PDF unopenable (#81 regression). */
export const INK = '#111111';
export const SHORT_WHITE = '#fff';
export const GREY_BORDER = '#ccc';
export const GREY_LINE = '#ddd';
export const HIGHLIGHT_YELLOW = '#f2c438';
export const MARKUP_GREEN = '#2d9d5c';
export const MARKUP_RED = '#dc3c3c';
export const SHAPE_RED = '#e5322d';
export const INK_BLUE = '#1a5fb4';
export const REDACT_RED = '#ff0000';
export const STAMP_GREEN = '#2e8b3d';
export const STAMP_BLUE = '#0b63c4';
export const STAMP_RED = '#d92626';
export const STAMP_AMBER = '#c7811a';
export const THEME_RED = '#bf3f3f';

/* Accent colors, chosen for contrast on white and on the dark theme's panels. */
export const TOOL_COLORS = {
  export: '#d43f8d',
  edit: '#e0457b',
  create: MARKUP_RED,
  combine: '#7a5af5',
  organize: MARKUP_GREEN,
  comment: '#e6a10a',
  'fill-sign': '#7a5af5',
  certificate: '#2f7bd9',
  ocr: MARKUP_GREEN,
  protect: '#5a62e6',
  redact: MARKUP_RED,
  compress: MARKUP_RED,
  form: '#8e4fd6',
  compare: '#2f7bd9',
  accessibility: '#2f7bd9',
  stamp: '#e6a10a',
  watermark: '#2f9cc7',
  'header-footer': '#e0457b',
  bates: '#5a62e6',
  'page-numbers': '#5a62e6',
  background: MARKUP_GREEN,
  batch: '#e07a1f',
  standards: MARKUP_GREEN,
  print: '#5f6b7a',
  split: MARKUP_GREEN,
  'insert-pages': MARKUP_GREEN,
  extract: MARKUP_GREEN,
  rotate: MARKUP_GREEN,
  crop: '#e0457b',
  link: '#2f7bd9',
  'add-text': '#e0457b',
  'add-image': '#e0457b',
  measure: '#e07a1f',
  flatten: '#5f6b7a',
  'read-aloud': '#2f7bd9',
  attachments: '#5f6b7a',
  layers: '#5f6b7a',
  signatures: '#7a5af5',
  'document-properties': '#5f6b7a',
  'all-tools': MARKUP_RED,
  convert: '#d43f8d',
};
