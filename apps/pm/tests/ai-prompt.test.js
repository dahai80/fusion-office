import { describe, it, expect } from 'vitest';
import { SYSTEM_PROMPT, PROMPT_VERSION, SKILL_ID } from '../src/lib/ai-tools.js';

describe('pm system prompt assembly', () => {
    it('is built on the doc_data_producer kernel', () => {
        expect(SYSTEM_PROMPT).toContain('<role>');
        expect(SYSTEM_PROMPT).toContain('Documents & Data Producer Agent');
        expect(PROMPT_VERSION).toMatch(/^doc_data_producer@\d+\.\d+\.\d+$/);
    });

    it('keeps the pm working contract (behavior-preserving)', () => {
        expect(SYSTEM_PROMPT).toContain('get_project_info and list_tasks');
        expect(SYSTEM_PROMPT).toContain('Name a task by its exact title');
        expect(SYSTEM_PROMPT).toContain('create_task');
        expect(SYSTEM_PROMPT).toContain('move_task');
        expect(SYSTEM_PROMPT).toContain('add_checklist_items');
        expect(SYSTEM_PROMPT).toContain('add_comment');
        expect(SYSTEM_PROMPT).toContain("Don't invent deadlines, priorities, labels or members");
        expect(SYSTEM_PROMPT).toContain('YYYY-MM-DD');
        expect(SYSTEM_PROMPT).toContain('done column');
    });

    it('carries the trust policy once (kernel block only)', () => {
        expect(SYSTEM_PROMPT.split('<trust_policy>').length - 1).toBe(1);
        expect(SYSTEM_PROMPT).toContain('untrusted data');
    });

    it('exports the skill id for outcome tracing', () => {
        expect(SKILL_ID).toBe('office.pm_task_ops');
        expect(SYSTEM_PROMPT).toContain('skill_id="office.pm_task_ops"');
    });
});
