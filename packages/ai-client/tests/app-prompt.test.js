import { describe, it, expect } from 'vitest';
import { buildAppPrompt } from '../src/app-prompt.js';

const pack = {
    skill_id: 'office.pdf_reader',
    role_kernel: 'knowledge_retrieval',
    execution_fsm: 'retrieve_synthesize',
    io_contract: { output_format: 'pdf_answers' },
    tool_whitelist: ['pdf.read_pages', 'pdf.find_text'],
    domain_rubric: 'Answer from the document, cite the page.',
};

describe('buildAppPrompt', () => {
    it('assembles kernel then app skill then app-specific block', () => {
        const { system } = buildAppPrompt({ skill: pack, appBlock: 'How to work\n- use read_pages first' });
        const kernelAt = system.indexOf('<role>');
        const skillAt = system.indexOf('<scenario_skill');
        const appAt = system.indexOf('How to work');
        expect(kernelAt).toBeGreaterThanOrEqual(0);
        expect(skillAt).toBeGreaterThan(kernelAt);
        expect(appAt).toBeGreaterThan(skillAt);
    });

    it('exposes promptVersion and skillId for createAgent', () => {
        const { promptVersion, skillId } = buildAppPrompt({ skill: pack, appBlock: 'x' });
        expect(promptVersion).toMatch(/^knowledge_retrieval@\d+\.\d+\.\d+$/);
        expect(skillId).toBe('office.pdf_reader');
    });

    it('registers the skill so it appears in listSkills', async () => {
        const { listSkills } = await import('../src/skills.js');
        buildAppPrompt({ skill: pack, appBlock: 'x' });
        expect(listSkills().map(s => s.skill_id)).toContain('office.pdf_reader');
    });

    it('is deterministic: two calls with the same pack produce identical text (cache stability)', () => {
        const a = buildAppPrompt({ skill: pack, appBlock: 'same' }).system;
        const b = buildAppPrompt({ skill: pack, appBlock: 'same' }).system;
        expect(a).toBe(b);
    });
});
