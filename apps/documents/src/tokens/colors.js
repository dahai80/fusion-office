export * from './values.js';
/**
 * The document editor's colour tokens: the text and highlight palettes,
 * their spoken names, and the OOXML highlight values. Plain hex throughout
 * so values round-trip into DOCX unchanged. This is the one file allowed to
 * spell hex values out — lib code and tests import from here.
 */

export const TEXT_COLORS = [
  '#000000', '#434343', '#666666', '#999999', '#b7b7b7', '#cccccc', '#efefef', '#ffffff',
  '#980000', '#ff0000', '#ff9900', '#ffff00', '#00ff00', '#00ffff', '#4a86e8', '#0000ff',
  '#9900ff', '#ff00ff', '#e6b8af', '#f4cccc', '#fce5cd', '#fff2cc', '#d9ead3', '#d0e0e3',
  '#c9daf8', '#cfe2f3', '#d9d2e9', '#ead1dc', '#cc4125', '#e06666', '#f6b26b', '#ffd966',
  '#93c47d', '#76a5af', '#6d9eeb', '#6fa8dc', '#8e7cc3', '#c27ba0', '#a61c00', '#cc0000',
  '#e69138', '#f1c232', '#6aa84f', '#45818e', '#3c78d8', '#3d85c6', '#674ea7', '#a64d79',
  '#85200c', '#990000', '#b45f06', '#bf9000', '#38761d', '#134f5c', '#1155cc', '#0b5394',
  '#351c75', '#741b47', '#5b0f00', '#660000', '#783f04', '#7f6000', '#274e13', '#0c343d',
];

export const HIGHLIGHT_COLORS = [
  '#ffff00', '#00ff00', '#00ffff', '#ff00ff', '#0000ff', '#ff0000', '#000080', '#008080',
  '#008000', '#800080', '#800000', '#808000', '#808080', '#c0c0c0', '#fff2cc', '#d9ead3',
];

/* Every swatch has a spoken name: the text palette is a row of grays, a row of hues, then the
   same ten hues from pale to darkest; the highlight palette uses the OOXML highlight names. */
const HUES = ['red berry', 'red', 'orange', 'yellow', 'green', 'cyan', 'cornflower blue', 'blue', 'purple', 'magenta'];
const HUE_TIERS = [
  ['Pale', ['#e6b8af', '#f4cccc', '#fce5cd', '#fff2cc', '#d9ead3', '#d0e0e3', '#c9daf8', '#cfe2f3', '#d9d2e9', '#ead1dc']],
  ['Light', ['#cc4125', '#e06666', '#f6b26b', '#ffd966', '#93c47d', '#76a5af', '#6d9eeb', '#6fa8dc', '#8e7cc3', '#c27ba0']],
  ['Dark', ['#a61c00', '#cc0000', '#e69138', '#f1c232', '#6aa84f', '#45818e', '#3c78d8', '#3d85c6', '#674ea7', '#a64d79']],
  ['Darker', ['#85200c', '#990000', '#b45f06', '#bf9000', '#38761d', '#134f5c', '#1155cc', '#0b5394', '#351c75', '#741b47']],
  ['Darkest', ['#5b0f00', '#660000', '#783f04', '#7f6000', '#274e13', '#0c343d']],
];

export const COLOR_NAMES = {
  '#000000': 'Black', '#434343': 'Darkest gray', '#666666': 'Dark gray', '#999999': 'Gray',
  '#b7b7b7': 'Light gray', '#cccccc': 'Lighter gray', '#efefef': 'Lightest gray', '#ffffff': 'White',
  '#980000': 'Red berry', '#ff0000': 'Red', '#ff9900': 'Orange', '#ffff00': 'Yellow', '#00ff00': 'Green',
  '#00ffff': 'Cyan', '#4a86e8': 'Cornflower blue', '#0000ff': 'Blue', '#9900ff': 'Purple', '#ff00ff': 'Magenta',
  ...Object.fromEntries(HUE_TIERS.flatMap(([tier, hexes]) => hexes.map((hex, i) => [hex, `${tier} ${HUES[i]}`]))),
  '#000080': 'Navy', '#008080': 'Teal', '#008000': 'Dark green', '#800080': 'Dark purple', '#800000': 'Dark red',
  '#808000': 'Olive', '#808080': 'Medium gray', '#c0c0c0': 'Silver',
};

/** The named highlight colors of ST_HighlightColor, as DOCX files carry them. */
export const NAMED_HIGHLIGHTS = {
  yellow: '#ffff00', green: '#00ff00', cyan: '#00ffff', magenta: '#ff00ff', blue: '#0000ff', red: '#ff0000',
  darkblue: '#000080', darkcyan: '#008080', darkgreen: '#008000', darkmagenta: '#800080', darkred: '#800000',
  darkyellow: '#808000', darkgray: '#808080', lightgray: '#c0c0c0', black: '#000000', white: '#ffffff',
};

/* Values used directly by src modules outside the palettes, named so no
// other file spells a hex. */
