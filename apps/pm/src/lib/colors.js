/**
 * The two palettes, their names, and the one check every colour that comes
 * in from outside has to pass. The values themselves live in the tokens
 * module — this file re-exports them and owns the validation.
 *
 * A colour is written straight into an element's style — a chip's
 * background, an avatar's fill — so it must be a colour and nothing else:
 * `url(https://…)` is a valid CSS background too, and one in an imported
 * label would have the browser fetch that address every time the label
 * drew. Only a plain hex value gets through; anything else falls back to
 * the palette.
 */

export {
  PROJECT_COLORS,
  LABEL_COLORS,
  COLOR_NAMES,
  PURPLE,
} from '../tokens/colors.js';

import { COLOR_NAMES } from '../tokens/colors.js';

/** A palette colour's name, or the value itself when it is not one of ours. */
export function colorName(hex) {
  const value = String(hex ?? '').trim();
  return COLOR_NAMES.get(value.toLowerCase()) || value;
}

const HEX = /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i;

/** True for a three- or six-digit hex string; nothing else is a colour this app stores. */
export function isHexColor(value) {
  return typeof value === 'string' && HEX.test(value.trim());
}

/** The value when it is a hex colour, otherwise the fallback. */
export function normalizeColor(value, fallback) {
  return isHexColor(value) ? value.trim() : fallback;
}
