// @vitest-environment jsdom
import { describe, expect, it, vi, beforeEach } from 'vitest';

const state = vi.hoisted(() => ({ configured: true, reply: '', error: null }));

vi.mock('@fusion-office/ai-client', async (importOriginal) => ({
    ...(await importOriginal()),
    isConfigured: () => state.configured,
    chat: vi.fn(async () => {
        if (state.error) throw state.error;
        return state.reply;
    }),
}));

const { createReadingPopup } = await import('../src/reading-popup.js');

function rect(top = 100, left = 50, width = 120, height = 20) {
    return { top, left, width, height, bottom: top + height, right: left + width };
}

describe('reading popup', () => {
    beforeEach(() => {
        document.body.innerHTML = '';
        state.configured = true;
        state.reply = 'The translated words.';
        state.error = null;
    });

    it('starts hidden and exposes visibility', () => {
        const popup = createReadingPopup();
        document.body.append(popup.root);
        expect(popup.visible).toBe(false);
        popup.show(rect());
        expect(popup.visible).toBe(true);
        popup.hide();
        expect(popup.visible).toBe(false);
    });

    it('translates the selection and shows the answer', async () => {
        const popup = createReadingPopup();
        document.body.append(popup.root);
        vi.spyOn(window, 'getSelection').mockReturnValue({ toString: () => 'Bonjour le monde' });
        popup.show(rect());
        popup.root.querySelector('[data-action="translate"]').click();
        await vi.waitFor(() => {
            expect(popup.root.querySelector('.reading-popup-answer').textContent).toBe(
                'The translated words.',
            );
        });
        expect(popup.busy).toBe(false);
        expect(popup.root.querySelector('.reading-popup-status').textContent).toBe('');
    });

    it('explains why AI is unavailable when not configured', async () => {
        state.configured = false;
        const popup = createReadingPopup({ isConfigured: () => state.configured });
        document.body.append(popup.root);
        vi.spyOn(window, 'getSelection').mockReturnValue({ toString: () => 'Some words' });
        popup.show(rect());
        popup.root.querySelector('[data-action="summarize"]').click();
        await vi.waitFor(() => {
            expect(popup.root.querySelector('.reading-popup-status').textContent).toContain(
                'AI is not set up',
            );
        });
    });

    it('maps a network failure to a friendly message', async () => {
        state.error = new TypeError('fetch failed');
        const popup = createReadingPopup();
        document.body.append(popup.root);
        vi.spyOn(window, 'getSelection').mockReturnValue({ toString: () => 'Some words' });
        popup.show(rect());
        popup.root.querySelector('[data-action="explain"]').click();
        await vi.waitFor(() => {
            expect(popup.root.querySelector('.reading-popup-status').textContent).toContain(
                'could not be reached',
            );
        });
        expect(popup.busy).toBe(false);
    });

    it('keeps an answer on screen while busy, hides once the selection collapses', async () => {
        state.reply = '';
        const popup = createReadingPopup();
        document.body.append(popup.root);
        const selection = { toString: () => 'Some words' };
        vi.spyOn(window, 'getSelection').mockReturnValue(selection);
        popup.show(rect());
        popup.root.querySelector('[data-action="translate"]').click();
        await vi.waitFor(() => {
            expect(popup.root.querySelector('.reading-popup-status').textContent).toContain(
                'returned nothing',
            );
        });
        // A fresh selection resets and repositions the popup.
        popup.show(rect(200));
        expect(popup.visible).toBe(true);
        expect(popup.root.querySelector('.reading-popup-status').textContent).toBe('');
        // A collapsed selection ends the popup.
        selection.toString = () => '';
        document.dispatchEvent(new Event('selectionchange'));
        expect(popup.visible).toBe(false);
    });
});
