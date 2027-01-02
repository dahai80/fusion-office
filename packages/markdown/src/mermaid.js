// Lazy mermaid renderer. The library is only imported when a diagram is
// actually requested, so apps without mermaid fences never load the chunk.
// Configuration matches apps/documents/src/lib/import-mermaid.js.
let mermaidModule = null;
let renderCount = 0;

function renderer() {
    if (!mermaidModule) {
        mermaidModule = (async () => {
            const mermaid = (await import('mermaid')).default;
            mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', flowchart: { htmlLabels: false }, theme: 'default' });
            console.log('[markdown] mermaid renderer initialized');
            return mermaid;
        })();
    }
    return mermaidModule;
}

export async function renderMermaidSvg(code) {
    const mermaid = await renderer();
    const { svg } = await mermaid.render(`md-diagram-${++renderCount}`, code);
    return svg;
}

function svgElement(svg) {
    const doc = new DOMParser().parseFromString(svg, 'image/svg+xml');
    if (doc.querySelector('parsererror')) throw new Error('mermaid produced invalid svg');
    const root = doc.documentElement;
    for (const node of [root, ...root.querySelectorAll('*')]) {
        for (const attr of [...node.attributes]) {
            if (attr.name.startsWith('on')) node.removeAttribute(attr.name);
        }
    }
    for (const script of root.querySelectorAll('script')) script.remove();
    return document.importNode(root, true);
}

// Replaces every <pre data-md-mermaid> in the container with its rendered
// diagram; a diagram that fails to render keeps its code block. Intended to
// run once after a streaming reply finishes, never mid-stream.
export async function upgradeMermaidFences(container) {
    const fences = container.querySelectorAll('pre[data-md-mermaid]');
    let upgraded = 0;
    for (const fence of fences) {
        try {
            const node = svgElement(await renderMermaidSvg(fence.textContent));
            const holder = document.createElement('div');
            holder.className = 'md-mermaid';
            holder.append(node);
            fence.replaceWith(holder);
            upgraded++;
        } catch (error) {
            console.warn('[markdown] mermaid render failed, keeping code block:', error?.message || error);
        }
    }
    return upgraded;
}
