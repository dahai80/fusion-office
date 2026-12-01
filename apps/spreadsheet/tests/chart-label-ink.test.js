import { expect, it } from 'vitest';
import { renderChartSvg, inkOn, SERIES_COLORS } from '../src/ui/chartsvg.js';
import { defaultChart } from '../src/core/charts.js';
import { C_0b0b0b, C_0e7490, C_337bfc, C_4a3aa7, C_8a5a00, C_918f88, C_e87ba4, C_eda100, C_ffffff } from '../src/tokens/colors.js';

it('picks dark or white label ink from the fill', () => {
  expect(inkOn(C_eda100)).toBe(C_0b0b0b);
  expect(inkOn(C_e87ba4)).toBe(C_0b0b0b);
  expect(inkOn(C_918f88)).toBe(C_0b0b0b);
  expect(inkOn(C_337bfc)).toBe(C_0b0b0b);
  expect(inkOn(C_4a3aa7)).toBe(C_ffffff);
  expect(inkOn(C_0e7490)).toBe(C_ffffff);
  expect(inkOn(C_8a5a00)).toBe(C_ffffff);
  expect(inkOn('nonsense')).toBe(C_ffffff);
  // Every palette color gets ink with at least 4.5:1 contrast.
  const lum = (hex) => { const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  for (const color of SERIES_COLORS) {
    const ink = inkOn(color);
    const [hi, lo] = ink === C_ffffff ? [1, lum(color)] : [lum(color), lum(C_0b0b0b)];
    expect((hi + 0.05) / (lo + 0.05)).toBeGreaterThanOrEqual(4.5);
  }
});

it('labels pie slices and stacked bars in ink that reads on their color', () => {
  const data = { categories: ['a', 'b'], series: [{ name: 'S', values: [3, 7] }] };
  const base = defaultChart({ r1: 0, c1: 0, r2: 2, c2: 1 }, { r: 0, c: 3 });
  const pie = renderChartSvg(data, { ...base, type: 'pie', colors: [C_eda100, C_4a3aa7] }, 480, 300);
  expect(pie).toContain('fill="' + C_0b0b0b + '">30%');
  expect(pie).toContain('fill="' + C_ffffff + '">70%');
  const stacked = renderChartSvg({ categories: ['a'], series: [{ name: 'S', values: [100] }] }, { ...base, type: 'column', stacked: true, labels: true, colors: [C_eda100] }, 480, 300);
  expect(stacked).toContain('fill="' + C_0b0b0b + '">100');
  void SERIES_COLORS;
});
