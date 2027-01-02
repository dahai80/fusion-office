import { fromMarkdown } from 'mdast-util-from-markdown';
import { gfmFromMarkdown } from 'mdast-util-gfm';
import { gfm } from 'micromark-extension-gfm';

export function parseGfm(text) {
    return fromMarkdown(String(text ?? ''), {
        extensions: [gfm()],
        mdastExtensions: [gfmFromMarkdown()],
    });
}
