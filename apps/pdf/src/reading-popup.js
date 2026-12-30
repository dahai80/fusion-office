import { el } from './lib/ui.js';
import * as AI from '@fusion-office/ai-client';
import { aiError } from './ai-panel.js';

const ACTIONS = [
    ['translate', 'Translate', 'Translate the selected text into English. Reply with only the translation.'],
    ['summarize', 'Summarize', 'Summarize the selected text in one or two short sentences.'],
    ['explain', 'Explain', 'Explain the selected text clearly for a general reader.'],
];

export function createReadingPopup({ isConfigured = () => AI.isConfigured(), inScope = () => true } = {}) {
    const status = el('p', { class: 'reading-popup-status muted', role: 'status' });
    const answer = el('div', {
        class: 'reading-popup-answer',
        role: 'region',
        'aria-label': 'Answer about the selection',
    });
    let busy = false;
    let request = 0;

    const buttons = ACTIONS.map(([id, label, prompt]) =>
        el('button', {
            class: 'btn reading-popup-btn',
            type: 'button',
            'data-action': id,
            // A default mousedown would clear the selection and close the popup
            // before the click lands; holding it keeps the words selected.
            onmousedown: (e) => e.preventDefault(),
            onclick: () => run(label, prompt),
        }, label),
    );

    const root = el(
        'div',
        { class: 'reading-popup', role: 'group', 'aria-label': 'AI actions for the selection', hidden: true },
        el('div', { class: 'reading-popup-actions' }, ...buttons),
        status,
        answer,
    );

    function position(rect) {
        const margin = 8;
        const box = root.getBoundingClientRect();
        const width = box.width || 240;
        const height = box.height || 48;
        let left = rect.left + rect.width / 2 - width / 2;
        let top = rect.top - height - margin;
        if (top < margin) top = rect.bottom + margin;
        if (top + height > window.innerHeight - margin)
            top = Math.max(margin, window.innerHeight - height - margin);
        left = Math.max(margin, Math.min(left, window.innerWidth - width - margin));
        root.style.left = `${Math.round(left)}px`;
        root.style.top = `${Math.round(top)}px`;
    }

    async function run(label, prompt) {
        const text = window.getSelection()?.toString().trim();
        if (!text || busy) return;
        if (!isConfigured()) {
            status.textContent = 'AI is not set up for this app. Ask your administrator to enable the AI service.';
            return;
        }
        const ticket = ++request;
        busy = true;
        buttons.forEach((b) => (b.disabled = true));
        status.textContent = `${label}…`;
        answer.textContent = '';
        try {
            console.log(`[pdf] reading popup: ${label} on ${text.length} chars`);
            const reply = await AI.chat({
                messages: [
                    {
                        role: 'system',
                        content: 'You help someone reading a PDF. Be concise. Answer in the language of the selected text unless the request says otherwise.',
                    },
                    { role: 'user', content: `${prompt}\n\nSelected text:\n${text}` },
                ],
                maxTokens: 1024,
            });
            if (ticket !== request) return;
            const out = String(reply || '').trim();
            if (!out) {
                status.textContent = 'The assistant returned nothing. Try again.';
                return;
            }
            console.log(`[pdf] reading popup: ${label} answered, ${out.length} chars`);
            answer.textContent = out;
            status.textContent = '';
        } catch (error) {
            if (ticket !== request) return;
            console.warn('[pdf] reading popup failed', error);
            status.textContent = aiError(error);
        } finally {
            if (ticket === request) {
                busy = false;
                buttons.forEach((b) => (b.disabled = false));
            }
        }
    }

    function show(rect) {
        request++;
        busy = false;
        buttons.forEach((b) => (b.disabled = false));
        status.textContent = '';
        answer.textContent = '';
        root.hidden = false;
        position(rect);
    }

    function hide() {
        request++;
        busy = false;
        root.hidden = true;
        status.textContent = '';
        answer.textContent = '';
    }

    // A selection inside the reading area offers the actions; a busy popup keeps
    // its answer on screen even when the selection collapses again.
    function onSelectionChange() {
        if (!root.hidden && busy) return;
        const selection = window.getSelection();
        const text = selection?.toString().trim();
        if (text && selection.rangeCount > 0 && inScope()) {
            show(selection.getRangeAt(0).getBoundingClientRect());
        } else if (!root.hidden) {
            hide();
        }
    }
    document.addEventListener('selectionchange', onSelectionChange);

    return {
        root,
        get visible() {
            return !root.hidden;
        },
        get busy() {
            return busy;
        },
        destroy() {
            document.removeEventListener('selectionchange', onSelectionChange);
            hide();
        },
        show,
        hide,
    };
}
