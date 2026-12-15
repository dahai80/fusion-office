import { describe, it, expect } from 'vitest';
import { defineSkill, skillPrompt, listSkills } from '../src/skills.js';

const basePack = () => ({
    skill_id: 'office.quarterly_biz_review',
    role_kernel: 'doc_data_producer',
    execution_fsm: 'draft_audit_loop',
    io_contract: { output_format: 'pptx' },
    tool_whitelist: ['office.xlsx.query_range', 'office.pptx.fill_template'],
    domain_rubric: '1. Totals must match Sheet1!G42. 2. YoY via table tool only.',
});

describe('scenario skills', () => {
    it('accepts a valid declarative pack', () => {
        const pack = defineSkill(basePack());
        expect(pack.skill_id).toBe('office.quarterly_biz_review');
    });

    it('rejects an unknown role_kernel', () => {
        const bad = { ...basePack(), role_kernel: 'hr_agent' };
        expect(() => defineSkill(bad)).toThrow(/unknown role kernel/i);
    });

    it('rejects an unknown execution_fsm', () => {
        const bad = { ...basePack(), execution_fsm: 'weekly_report_fsm' };
        expect(() => defineSkill(bad)).toThrow(/unknown execution fsm/i);
    });

    it('rejects a missing skill_id or empty tool whitelist', () => {
        expect(() => defineSkill({ ...basePack(), skill_id: '' })).toThrow(/skill_id/i);
        expect(() => defineSkill({ ...basePack(), tool_whitelist: [] })).toThrow(/tool_whitelist/i);
        expect(() => defineSkill({ ...basePack(), tool_whitelist: 'xlsx.read' })).toThrow(/tool_whitelist/i);
    });

    it('rejects a missing io_contract output_format', () => {
        const bad = basePack();
        delete bad.io_contract;
        expect(() => defineSkill(bad)).toThrow(/io_contract/i);
    });

    it('renders the layer-2 prompt: rubric, whitelist, artifact contract', () => {
        const text = skillPrompt(basePack());
        expect(text).toContain('office.quarterly_biz_review');
        expect(text).toContain('office.xlsx.query_range');
        expect(text).toContain('Sheet1!G42');
        expect(text).toContain('artifact');
    });

    it('keeps the rendered skill block compact', () => {
        expect(skillPrompt(basePack()).split('\n').length).toBeLessThanOrEqual(60);
    });

    it('lists registered skills without mutating the pack', () => {
        defineSkill(basePack());
        expect(listSkills().map(s => s.skill_id)).toContain('office.quarterly_biz_review');
    });
});
