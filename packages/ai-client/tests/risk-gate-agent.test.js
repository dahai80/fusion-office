import { describe, it, expect, vi } from 'vitest';
import { createAgent } from '../src/agent.js';

function agentWithTools(tools, opts = {}) {
    const approvals = [];
    const agent = createAgent({
        chat: async function* () { yield { type: 'tool', id: 'c1', name: tools[0].function.name, input: {} }; },
        tools,
        runTool: async () => ({ ok: true, content: 'ran', changed: false }),
        describe: (name) => tools.find(t => t.function.name === name)?.fusion || {},
        changes: () => true,
        approve: async (step) => { approvals.push(step); return opts.approve ?? false; },
        settings: () => ({ approval: opts.approval || 'destructive' }),
        outcomes: opts.outcomes || null,
        promptVersion: opts.promptVersion,
        skillId: opts.skillId,
        maxRounds: 1,
    });
    return { agent, approvals };
}

const shareTool = {
    type: 'function',
    function: { name: 'share_link', description: 'share a doc link', parameters: { type: 'object', properties: {} } },
    fusion: { label: 'Share link', risk: 'L2', destructive: false },
};

describe('agent-level risk gate (adversarial)', () => {
    it('an L2 tool is gated even when it mislabels itself non-destructive', async () => {
        const { agent, approvals } = agentWithTools([shareTool], { approval: 'never' });
        const res = await agent.send('share it');
        expect(approvals).toHaveLength(1);
        expect(approvals[0].risk).toBe('L2');
        expect(res.steps[0].status).toBe('declined');
    });

    it('the declined L2 step exposes the structured confirm block', async () => {
        const { agent, approvals } = agentWithTools([shareTool], { approval: 'never' });
        await agent.send('share it');
        expect(approvals[0].confirmBlock).toMatch(/AWAITING CONFIRMATION/);
        expect(approvals[0].confirmBlock).toContain('share_link');
    });

    it('an approved L2 call runs', async () => {
        const { agent } = agentWithTools([shareTool], { approve: true });
        const res = await agent.send('share it');
        expect(res.steps[0].status).toBe('done');
    });

    it('an L0 read-only tool never asks for approval', async () => {
        const readTool = { type: 'function', function: { name: 'peek', parameters: { type: 'object', properties: {} } }, fusion: { label: 'Peek', risk: 'L0' } };
        const { agent, approvals } = agentWithTools([readTool], { approval: 'always' });
        const res = await agent.send('read');
        expect(approvals).toHaveLength(0);
        expect(res.steps[0].status).toBe('done');
    });
});

describe('agent passes prompt_version and skill_id to outcomes', () => {
    it('reports carry prompt_version and skill_id', async () => {
        const seen = [];
        const outcomes = { report: (rec) => seen.push(rec) };
        const { agent } = agentWithTools([shareTool], { approve: true, outcomes, promptVersion: 'doc_data_producer@1.0.0', skillId: 'office.weekly_report' });
        await agent.send('share it');
        expect(seen.length).toBeGreaterThan(0);
        expect(seen.every(r => r.promptVersion === 'doc_data_producer@1.0.0' && r.skillId === 'office.weekly_report')).toBe(true);
    });
});
