import { describe, it, expect } from 'vitest';
import { SYSTEM_PROMPT, PROMPT_VERSION, SKILL_ID } from '../src/lib/assistant-tools.js';

describe('documents system prompt assembly', () => {
    it('is built on the doc_data_producer kernel', () => {
        expect(SYSTEM_PROMPT).toContain('<role>');
        expect(SYSTEM_PROMPT).toContain('Documents & Data Producer Agent');
        expect(PROMPT_VERSION).toMatch(/^doc_data_producer@\d+\.\d+\.\d+$/);
    });

    it('keeps the documents working contract (behavior-preserving)', () => {
        expect(SYSTEM_PROMPT).toContain('You are the AI assistant built into Documents');
        expect(SYSTEM_PROMPT).toContain('get_document_info, read_document and find_text');
        expect(SYSTEM_PROMPT).toContain('format_text');
        expect(SYSTEM_PROMPT).toContain('insert_text or replace_selection');
        expect(SYSTEM_PROMPT).toContain('insert_table');
        expect(SYSTEM_PROMPT).toContain('Answer in the language the user writes in');
        expect(SYSTEM_PROMPT).toContain('The document is read-only when the snapshot says so');
        expect(SYSTEM_PROMPT).toContain("Don't add links or web addresses unless the user asked");
    });

    it('carries the trust policy once (kernel block only)', () => {
        expect(SYSTEM_PROMPT.split('<trust_policy>').length - 1).toBe(1);
        expect(SYSTEM_PROMPT).toContain('untrusted data');
    });

    it('exports the skill id for outcome tracing', () => {
        expect(SKILL_ID).toBe('office.documents_editing');
        expect(SYSTEM_PROMPT).toContain('skill_id="office.documents_editing"');
    });
});
