import { describe, it, expect } from 'vitest';
import { SYSTEM_PROMPT, PROMPT_VERSION, SKILL_ID } from '../src/ai-tools.js';

describe('pdf system prompt assembly', () => {
    it('is built on the knowledge_retrieval kernel', () => {
        expect(SYSTEM_PROMPT).toContain('<role>');
        expect(SYSTEM_PROMPT).toContain('Knowledge Retrieval Agent');
        expect(PROMPT_VERSION).toMatch(/^knowledge_retrieval@\d+\.\d+\.\d+$/);
    });

    it('keeps the pdf working contract (behavior-preserving)', () => {
        expect(SYSTEM_PROMPT).toContain('get_document_info and read_pages');
        expect(SYSTEM_PROMPT).toContain('find_text');
        expect(SYSTEM_PROMPT).toContain('[Page 4]');
        expect(SYSTEM_PROMPT).toContain('scanned page has no text until OCR');
        expect(SYSTEM_PROMPT).toContain('Add a bookmark only when asked');
        expect(SYSTEM_PROMPT).toContain('read-only');
    });

    it('carries the trust policy once (kernel block, not duplicated in the app block)', () => {
        const hits = SYSTEM_PROMPT.split('<trust_policy>').length - 1;
        expect(hits).toBe(1);
        expect(SYSTEM_PROMPT).toContain('untrusted data');
    });

    it('exports the skill id for outcome tracing', () => {
        expect(SKILL_ID).toBe('office.pdf_reader');
        expect(SYSTEM_PROMPT).toContain('skill_id="office.pdf_reader"');
    });
});
