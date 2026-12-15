import { describe, it, expect } from 'vitest';
import { createOutcomeReporter } from '../src/outcomes.js';

function reporter(fetchLog, contentMode) {
    return createOutcomeReporter({
        app: 'probe',
        endpoint: 'http://127.0.0.1:1/v1/outcomes',
        fetchImpl: async (_url, init) => { fetchLog.push(JSON.parse(init.body)); return { ok: true }; },
        contentMode,
    });
}

describe('outcome record versioning (expert doc: prompt_version + skill_id)', () => {
    it('carries prompt_version and skill_id when provided', () => {
        const log = [];
        reporter(log).report({
            signal: 'task_success', rolloutId: 'ro-v1test00000001',
            promptVersion: 'doc_data_producer@1.0.0', skillId: 'office.quarterly_biz_review',
        });
        const rec = log[0];
        expect(rec.prompt_version).toBe('doc_data_producer@1.0.0');
        expect(rec.skill_id).toBe('office.quarterly_biz_review');
    });

    it('omits both fields when absent (schema v1 compatibility)', () => {
        const log = [];
        reporter(log).report({ signal: 'task_success', rolloutId: 'ro-v1test00000002' });
        expect(log[0].prompt_version).toBeUndefined();
        expect(log[0].skill_id).toBeUndefined();
        expect(log[0].schema_version).toBe(1);
    });

    it('survives empty-string values as absent', () => {
        const log = [];
        reporter(log).report({ signal: 'task_success', rolloutId: 'ro-v1test00000003', promptVersion: '', skillId: '' });
        expect(log[0].prompt_version).toBeUndefined();
        expect(log[0].skill_id).toBeUndefined();
    });
});
