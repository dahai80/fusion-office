import { describe, it, expect } from 'vitest';
import { SYSTEM_PROMPT, PROMPT_VERSION, SKILL_ID } from '../src/core/aiagent.js';
import { planSystemPrompt } from '../src/core/aiplan.js';

describe('spreadsheet system prompt assembly', () => {
    it('is built on the doc_data_producer kernel', () => {
        expect(SYSTEM_PROMPT).toContain('<role>');
        expect(SYSTEM_PROMPT).toContain('Documents & Data Producer Agent');
        expect(PROMPT_VERSION).toMatch(/^doc_data_producer@\d+\.\d+\.\d+$/);
    });

    it('keeps the spreadsheet working contract (behavior-preserving)', () => {
        expect(SYSTEM_PROMPT).toContain('You are the AI assistant built into Spreadsheet');
        expect(SYSTEM_PROMPT).toContain('get_workbook_info, read_range and find');
        expect(SYSTEM_PROMPT).toContain("Don't do arithmetic in your head");
        expect(SYSTEM_PROMPT).toContain('write_cells');
        expect(SYSTEM_PROMPT).toContain('fill_formula');
        expect(SYSTEM_PROMPT).toContain('grep_rollouts');
        expect(SYSTEM_PROMPT).toContain('Excel syntax');
        expect(SYSTEM_PROMPT).toContain('dynamic arrays');
        expect(SYSTEM_PROMPT).toContain('Dates are serial numbers');
        expect(SYSTEM_PROMPT).toContain('TableName[Column]');
        expect(SYSTEM_PROMPT).toContain('IMPORTDATA');
    });

    it('carries the trust policy once (kernel block only)', () => {
        expect(SYSTEM_PROMPT.split('<trust_policy>').length - 1).toBe(1);
        expect(SYSTEM_PROMPT).toContain('untrusted data');
    });

    it('exports the skill id for outcome tracing', () => {
        expect(SKILL_ID).toBe('office.spreadsheet_modeling');
        expect(SYSTEM_PROMPT).toContain('skill_id="office.spreadsheet_modeling"');
    });

    it('plan mode still appends the planning addendum on the assembled prompt', () => {
        expect(planSystemPrompt()).toContain(SYSTEM_PROMPT);
        expect(planSystemPrompt()).toContain('Planning mode');
        expect(planSystemPrompt()).toContain('apply_plan');
    });
});
