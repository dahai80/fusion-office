// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { closeMenu, openMenu } from '../src/lib/menu.js';

const pointerenter = (target, x = 100, y = 200, { pointerType = 'mouse' } = {}) => {
    const e = new Event('pointerenter', { bubbles: false });
    Object.defineProperty(e, 'pointerType', { value: pointerType });
    Object.defineProperty(e, 'clientX', { value: x });
    Object.defineProperty(e, 'clientY', { value: y });
    target.dispatchEvent(e);
};
const pointermove = (x, y) => {
    const e = new Event('pointermove', { bubbles: true });
    Object.defineProperty(e, 'clientX', { value: x });
    Object.defineProperty(e, 'clientY', { value: y });
    document.dispatchEvent(e);
};

let anchor;
beforeEach(() => {
    document.body.innerHTML = '';
    anchor = document.createElement('button');
    document.body.append(anchor);
    pointermove(100, 200);
});
afterEach(() => {
    closeMenu();
});

it('a cursor that never moved since the menu opened does not steal focus', () => {
    const opened = openMenu({
        anchor,
        items: [
            { label: 'First', onSelect: () => {} },
            { label: 'Print', onSelect: () => {} },
        ],
    });
    expect(document.activeElement.textContent).toBe('First');
    // The browser synthesizes pointerenter for the item under the resting cursor, and the
    // synthetic event reports the very spot the menu opened at.
    const under = opened.menu.querySelectorAll('button')[1];
    pointerenter(under, 100, 200);
    expect(document.activeElement.textContent).toBe('First');
});

it('a cursor that moved after the menu opened focuses the entered item', () => {
    openMenu({
        anchor,
        items: [
            { label: 'First', onSelect: () => {} },
            { label: 'Second', onSelect: () => {} },
        ],
    });
    expect(document.activeElement.textContent).toBe('First');
    pointermove(120, 210);
    pointerenter(openedItem('Second'), 120, 210);
    expect(document.activeElement.textContent).toBe('Second');
});

it('a resting cursor does not hover-open a submenu', () => {
    vi.useFakeTimers();
    openMenu({
        anchor,
        items: [
            {
                label: 'View',
                items: [{ label: 'Fit width', onSelect: () => {} }],
            },
        ],
    });
    pointerenter(openedItem('View'), 100, 200);
    vi.advanceTimersByTime(500);
    expect(document.querySelectorAll('[role="menu"]').length).toBe(1);
    vi.useRealTimers();
});

it('a moved cursor hover-opens a submenu', () => {
    vi.useFakeTimers();
    openMenu({
        anchor,
        items: [
            {
                label: 'View',
                items: [{ label: 'Fit width', onSelect: () => {} }],
            },
        ],
    });
    pointermove(130, 220);
    pointerenter(openedItem('View'), 130, 220);
    vi.advanceTimersByTime(200);
    const subs = [...document.querySelectorAll('[role="menu"]')];
    expect(subs.length).toBe(2);
    expect(subs[1].getAttribute('aria-label')).toBe('View');
    vi.useRealTimers();
});

function openedItem(label) {
    const buttons = [...document.querySelectorAll('[role="menu"] > button')];
    const found = buttons.find((b) => b.textContent.includes(label));
    if (!found) throw new Error(`no menu item ${label}`);
    return found;
}
