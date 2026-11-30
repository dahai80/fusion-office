/**
 * The app's colour tokens: every palette value lives here, named once.
 * This is the single file allowed to spell hex values out — lib code and
 * tests import the names, so a palette change touches this file only.
 */

export const PURPLE = '#8833eb';
export const TEAL = '#0d9488';
export const AMBER = '#d97706';
export const ROSE = '#dc4b6a';
export const INDIGO = '#4f63f0';
export const BLUE = '#2382c4';
export const OLIVE = '#5f7d2f';
export const RUST = '#b4552e';
export const VIOLET = '#7c53c9';
export const SLATE = '#64748b';

export const INK_DARK = '#17171a';
export const INK_LIGHT = '#ffffff';

/* First entry leads, so it is the brand purple: it is what a first project
   and the owner's avatar get. The old brand blue keeps a slot of its own so
   projects already coloured with it still match a swatch here. */
export const PROJECT_COLORS = [
  PURPLE, TEAL, AMBER, ROSE, INDIGO, BLUE, OLIVE, RUST,
];

export const LABEL_COLORS = [
  BLUE, TEAL, OLIVE, AMBER, RUST, ROSE, VIOLET, SLATE,
];

/** What each swatch in those two palettes is called. */
export const COLOR_NAMES = new Map([
  [PURPLE, 'Purple'], [TEAL, 'Teal'], [AMBER, 'Amber'],
  [ROSE, 'Rose'], [INDIGO, 'Indigo'], [BLUE, 'Blue'],
  [OLIVE, 'Olive'], [RUST, 'Rust'], [VIOLET, 'Violet'],
  [SLATE, 'Slate'],
]);
