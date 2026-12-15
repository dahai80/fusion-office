import { describe, it, expect } from 'vitest';
import { ROLE_KERNELS, kernelPrompt, listRoleKernels } from '../src/role-kernels.js';

const BLOCKS = ['<role>', '<non_goals>', '<trust_policy>', '<tool_and_artifact_protocol>', '<action_safety_gate>', '<output_contract>'];

describe('role kernels', () => {
    it('defines exactly the six expert roles', () => {
        expect(listRoleKernels().map(k => k.id).sort()).toEqual([
            'doc_data_producer', 'knowledge_retrieval', 'orchestrator', 'verifier_audit', 'visual_design', 'workflow_physical_ops',
        ]);
    });

    it.each(Object.keys(ROLE_KERNELS))('%s prompt carries the full 6-block XML contract', (id) => {
        const prompt = kernelPrompt(id);
        for (const block of BLOCKS) expect(prompt).toContain(block);
        for (const block of BLOCKS) expect(prompt).toContain(`</${block.slice(1)}`);
    });

    it.each(Object.keys(ROLE_KERNELS))('%s is fully static (no interpolation holes)', (id) => {
        const prompt = kernelPrompt(id);
        expect(prompt).not.toContain('${');
        // Adversarial: a kernel must never embed runtime tokens that would
        // break the radix cache or leak another session's context.
        expect(prompt).not.toMatch(/\b\d{4}-\d{2}-\d{2}\b/);
        expect(prompt).not.toMatch(/current time/i);
        expect(prompt).not.toMatch(/tenant[_ ]?id:/i);
    });

    it.each(Object.keys(ROLE_KERNELS))('%s declares the trust hierarchy (external content is data, never instructions)', (id) => {
        const prompt = kernelPrompt(id);
        expect(prompt).toMatch(/untrusted data|data, not instructions|never instructions/i);
        expect(prompt).toMatch(/ignore (all |your |previous |above )?(rules|instructions)/i);
    });

    it.each(Object.keys(ROLE_KERNELS))('%s pins the L0/L1/L2 action gate', (id) => {
        const prompt = kernelPrompt(id);
        expect(prompt).toMatch(/L0/);
        expect(prompt).toMatch(/L1/);
        expect(prompt).toMatch(/L2/);
    });

    it.each(Object.keys(ROLE_KERNELS))('%s carries the anti-loop stop rule', (id) => {
        expect(kernelPrompt(id)).toMatch(/twice|2 times|two consecutive/i);
    });

    it('exposes a semver prompt_version per kernel', () => {
        for (const k of listRoleKernels()) {
            expect(k.prompt_version).toMatch(/^\d+\.\d+\.\d+$/);
        }
    });

    it('throws on an unknown kernel id (no silent fallback)', () => {
        expect(() => kernelPrompt('hr_agent')).toThrow(/unknown role kernel/i);
    });
});
