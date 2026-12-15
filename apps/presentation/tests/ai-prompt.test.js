import { describe, it, expect } from 'vitest';
import { SYSTEM_PROMPT, PROMPT_VERSION, SKILL_ID } from '../src/assistant.js';

describe('presentation system prompt assembly', () => {
    it('is built on the doc_data_producer kernel', () => {
        expect(SYSTEM_PROMPT).toContain('<role>');
        expect(SYSTEM_PROMPT).toContain('Documents & Data Producer Agent');
        expect(PROMPT_VERSION).toMatch(/^doc_data_producer@\d+\.\d+\.\d+$/);
    });

    it('keeps the presentation working contract (behavior-preserving)', () => {
        expect(SYSTEM_PROMPT).toContain('You are the AI assistant built into Presentation');
        expect(SYSTEM_PROMPT).toContain('get_presentation, read_slide and find_text');
        expect(SYSTEM_PROMPT).toContain('set_text');
        expect(SYSTEM_PROMPT).toContain('add_slide');
        expect(SYSTEM_PROMPT).toContain('inches');
        expect(SYSTEM_PROMPT).toContain('margins of at least 0.5 in');
        expect(SYSTEM_PROMPT).toContain('at most about six concise bullets');
        expect(SYSTEM_PROMPT).toContain('format_text');
        expect(SYSTEM_PROMPT).toContain("Don't add links or web addresses unless the user asked");
        expect(SYSTEM_PROMPT).toContain('You cannot browse the web');
    });

    it('carries the trust policy once (kernel block only)', () => {
        expect(SYSTEM_PROMPT.split('<trust_policy>').length - 1).toBe(1);
        expect(SYSTEM_PROMPT).toContain('untrusted data');
    });

    it('exports the skill id for outcome tracing', () => {
        expect(SKILL_ID).toBe('office.presentation_design');
        expect(SYSTEM_PROMPT).toContain('skill_id="office.presentation_design"');
    });
});
