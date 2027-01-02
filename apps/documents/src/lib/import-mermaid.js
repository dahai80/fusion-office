import { SVG_MIME, svgInfo } from '../engine/svg-images.js';
import { decodeImage, validateImageAssets, EMU_PER_PX, EMU_PER_INCH } from '../engine/images.js';

// Imported ```mermaid fenced blocks become rendered SVG diagram pictures. The
// raw Markdown is pre-processed by fenceMermaid, which swaps each block for a
// plain marker line that survives both the formatted (HTML fragment) and the
// plain-text import paths; importMermaid then replaces every marker with a
// real picture. The diagram source rides in the picture's alt text so the
// Markdown export can write the fence back.
const MAX_DIAGRAMS = 50;
const MAX_ALT = 2000;
const FENCE = /^```mermaid[^\n]*\n([\s\S]*?)^```[^\n]*$/gm;
const markerPattern = () => /MERMAIDBLOCK(\d+)MERMAID/g;
const marker = index => `MERMAIDBLOCK${index}MERMAID`;

export function fenceMermaid(source) {
    const diagrams = [];
    const text = String(source ?? '').replace(FENCE, (block, code) => {
        if (diagrams.length >= MAX_DIAGRAMS || !code.trim()) return block;
        diagrams.push(code.trim());
        return marker(diagrams.length - 1);
    });
    console.log(`[documents] mermaid import: ${diagrams.length} fenced block(s) found`);
    return { text, diagrams };
}

let mermaidModule = null;
function renderer() {
    if (!mermaidModule) {
        mermaidModule = (async () => {
            const mermaid = (await import('mermaid')).default;
            mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', flowchart: { htmlLabels: false }, theme: 'default' });
            console.log('[documents] mermaid renderer initialized');
            return mermaid;
        })();
    }
    return mermaidModule;
}

// Resolve CSS variables against the diagram's own custom properties and drop
// scriptable attributes, so the SVG paints on a canvas and stays inert.
export function sanitizeSvg(text) {
    const doc = new DOMParser().parseFromString(text, 'image/svg+xml');
    const root = doc.documentElement;
    const custom = {};
    for (const declaration of (root.getAttribute('style') || '').split(';')) {
        const match = /^\s*(--[\w-]+)\s*:\s*(.+?)\s*$/.exec(declaration);
        if (match && !/color\(|calc\(/.test(match[2])) custom[match[1]] = match[2];
    }
    const resolve = (value, depth = 0) => {
        if (depth > 8) return value;
        const next = value.replace(/var\(\s*(--[\w-]+)\s*(?:,\s*([\s\S]*))?\)/, (m, name, fallback) =>
            Object.hasOwn(custom, name) ? custom[name] : (fallback === undefined ? '' : fallback));
        return next === value ? value : resolve(next, depth + 1);
    };
    const drop = /var\(|color\(|calc\(|env\(|attr\(|:|\//;
    for (const node of [root, ...root.querySelectorAll('*')]) {
        for (const attr of [...node.attributes]) {
            const name = attr.name;
            if (name === 'style' || name === 'filter' || name === 'font-family' || name === 'role' || name.startsWith('on') || name.startsWith('aria-') || name.startsWith('data-')) {
                node.removeAttribute(name); continue;
            }
            if (['xmlns', 'id', 'class'].includes(name) || !attr.value.includes('var(')) continue;
            const resolved = resolve(attr.value);
            if (drop.test(resolved)) node.removeAttribute(name);
            else node.setAttribute(name, resolved);
        }
    }
    return new XMLSerializer().serializeToString(root);
}

let renderCount = 0;
export async function renderMermaidSvg(code) {
    const mermaid = await renderer();
    const { svg } = await mermaid.render(`mermaid-diagram-${++renderCount}`, code);
    return sanitizeSvg(svg);
}

async function insertDiagram(engine, start, end, code) {
    const model = engine.model;
    const svg = await renderMermaidSvg(code);
    const bytes = new TextEncoder().encode(svg);
    const info = svgInfo(bytes);
    const asset = { mime: SVG_MIME, bytes };
    validateImageAssets(model.assets, asset);
    const bitmap = await decodeImage(asset);
    let suffix = 0, key = 'mermaid-0';
    while (model.assets[key]) key = `mermaid-${++suffix}`;
    model.assets[key] = asset;
    engine.images.set(key, bitmap);
    try {
        const limit = 22 * EMU_PER_INCH;
        const width = Math.min(Math.max(1, Math.round(info.width * EMU_PER_PX)), limit);
        const height = Math.min(Math.max(1, Math.round(info.height * EMU_PER_PX)), limit);
        let failure = null;
        engine.execute(() => {
            model.select(start, end);
            model.insertImage(key, { width, height, alt: `mermaid\n${code}`.slice(0, MAX_ALT) });
        }, error => { failure = error; });
        if (failure) throw failure;
        console.log(`[documents] mermaid import: diagram placed at ${Math.round(info.width)}x${Math.round(info.height)}px`);
    } catch (error) {
        delete model.assets[key];
        engine.images.delete(key);
        bitmap.close();
        throw error;
    }
}

// Replaces every marker with its rendered diagram; a diagram that cannot be
// rendered keeps its fenced source as text instead of failing the import.
export async function importMermaid(engine, diagrams) {
    const model = engine.model;
    let applied = 0;
    while (applied < diagrams.length) {
        const match = markerPattern().exec(model.text);
        if (!match) break;
        const index = Number(match[1]);
        if (!(index >= 0 && index < diagrams.length)) {
            console.warn('[documents] mermaid import skipped an unknown diagram marker');
            break;
        }
        const start = match.index, end = start + match[0].length;
        try {
            await insertDiagram(engine, start, end, diagrams[index]);
        } catch (error) {
            console.warn('[documents] mermaid import kept the diagram as code:', error?.message || error);
            let failure = null;
            engine.execute(() => {
                model.select(start, end);
                model.replace('```mermaid\n' + diagrams[index] + '\n```');
            }, error => { failure = error; });
            if (failure) console.warn('[documents] mermaid import could not restore the source block:', failure?.message || failure);
        }
        applied++;
    }
    return applied;
}
