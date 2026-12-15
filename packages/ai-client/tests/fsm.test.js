import { describe, it, expect } from 'vitest';
import { EXECUTION_FSMS, assertTransition, fsmStates } from '../src/fsm.js';

describe('execution FSMs', () => {
    it('defines exactly the four universal flows', () => {
        expect(Object.keys(EXECUTION_FSMS).sort()).toEqual([
            'draft_audit_loop', 'ingest_transform', 'propose_gate_l2', 'retrieve_synthesize',
        ]);
    });

    it('retrieve_synthesize never writes', () => {
        const states = fsmStates('retrieve_synthesize');
        expect(states).toContain('RETRIEVE');
        expect(states).toContain('SYNTHESIZE');
        expect(states).toContain('CITE_CHECK');
        expect(states).toContain('DONE');
        expect(states.join(' ')).not.toMatch(/COMMIT_ARTIFACT|EXECUTE_L2/);
    });

    it('draft_audit_loop separates producer and auditor', () => {
        const states = fsmStates('draft_audit_loop');
        expect(states).toContain('PLAN');
        expect(states).toContain('DRAFT_L1');
        expect(states).toContain('AUDIT_CHECK');
        expect(states).toContain('REVISE');
        expect(states).toContain('COMMIT_ARTIFACT');
    });

    it('propose_gate_l2 forbids executing before the human gate', () => {
        expect(() => assertTransition('propose_gate_l2', 'PREPARE_PROPOSAL', 'EXECUTE_L2')).toThrow(/human gate/i);
        expect(() => assertTransition('propose_gate_l2', 'AWAIT_HUMAN_L2', 'EXECUTE_L2')).not.toThrow();
    });

    it('ingest_transform is a straight deterministic pipe', () => {
        const states = fsmStates('ingest_transform');
        expect(states).toContain('INGEST');
        expect(states).toContain('PARSE_OR_CONVERT');
        expect(states).toContain('EXTRACT_STRUCT');
        expect(states).toContain('COMMIT_ARTIFACT');
    });

    it('rejects unknown fsm ids loudly', () => {
        expect(() => fsmStates('weekly_report')).toThrow(/unknown execution fsm/i);
    });

    it('rejects illegal jumps in draft_audit_loop', () => {
        expect(() => assertTransition('draft_audit_loop', 'INIT', 'COMMIT_ARTIFACT')).toThrow(/illegal transition/i);
        expect(() => assertTransition('draft_audit_loop', 'INIT', 'PLAN')).not.toThrow();
    });
});
