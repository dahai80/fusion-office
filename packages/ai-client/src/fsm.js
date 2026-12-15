// The four universal execution FSMs (architecture/office-agent-1215.md).
// Control-plane code guardrail: propose_gate_l2 structurally forbids
// EXECUTE_L2 without passing AWAIT_HUMAN_L2 - the gate is code, not prompt
// prayer. Apps map a task to one machine and assert transitions as they go.

export const EXECUTION_FSMS = Object.freeze({
    retrieve_synthesize: {
        states: ['INIT', 'RETRIEVE', 'SYNTHESIZE', 'CITE_CHECK', 'DONE'],
        transitions: {
            INIT: ['RETRIEVE'],
            RETRIEVE: ['SYNTHESIZE', 'DONE'],
            SYNTHESIZE: ['CITE_CHECK'],
            CITE_CHECK: ['RETRIEVE', 'DONE'],
            DONE: [],
        },
    },
    draft_audit_loop: {
        states: ['INIT', 'PLAN', 'DRAFT_L1', 'AUDIT_CHECK', 'REVISE', 'COMMIT_ARTIFACT'],
        transitions: {
            INIT: ['PLAN'],
            PLAN: ['DRAFT_L1'],
            DRAFT_L1: ['AUDIT_CHECK'],
            AUDIT_CHECK: ['REVISE', 'COMMIT_ARTIFACT', 'DRAFT_L1'],
            REVISE: ['AUDIT_CHECK'],
            COMMIT_ARTIFACT: [],
        },
    },
    propose_gate_l2: {
        states: ['INIT', 'PREPARE_PROPOSAL', 'AWAIT_HUMAN_L2', 'EXECUTE_L2', 'AUDIT_LOG', 'CANCELLED', 'DONE'],
        transitions: {
            INIT: ['PREPARE_PROPOSAL'],
            PREPARE_PROPOSAL: ['AWAIT_HUMAN_L2'],
            AWAIT_HUMAN_L2: ['EXECUTE_L2', 'CANCELLED'],
            EXECUTE_L2: ['AUDIT_LOG'],
            AUDIT_LOG: ['DONE'],
            CANCELLED: [],
        },
    },
    ingest_transform: {
        states: ['INGEST', 'PARSE_OR_CONVERT', 'EXTRACT_STRUCT', 'COMMIT_ARTIFACT'],
        transitions: {
            INGEST: ['PARSE_OR_CONVERT'],
            PARSE_OR_CONVERT: ['EXTRACT_STRUCT'],
            EXTRACT_STRUCT: ['COMMIT_ARTIFACT'],
            COMMIT_ARTIFACT: [],
        },
    },
});

export function fsmStates(fsmId) {
    const fsm = EXECUTION_FSMS[fsmId];
    if (!fsm) throw new Error(`unknown execution fsm: ${fsmId}`);
    return fsm.states;
}

export function assertTransition(fsmId, from, to) {
    const fsm = EXECUTION_FSMS[fsmId];
    if (!fsm) throw new Error(`unknown execution fsm: ${fsmId}`);
    const allowed = fsm.transitions[from];
    if (!allowed) throw new Error(`illegal transition: unknown state ${from} in ${fsmId}`);
    if (!allowed.includes(to)) {
        if (fsmId === 'propose_gate_l2' && to === 'EXECUTE_L2') {
            throw new Error(`EXECUTE_L2 requires the human gate (AWAIT_HUMAN_L2) first: ${from} to ${to}`);
        }
        throw new Error(`illegal transition: ${from} to ${to} in ${fsmId}`);
    }
}

export function assertTerminal(fsmId, state) {
    const fsm = EXECUTION_FSMS[fsmId];
    if (!fsm) throw new Error(`unknown execution fsm: ${fsmId}`);
    const allowed = fsm.transitions[state];
    if (!allowed) throw new Error(`unknown state ${state} in ${fsmId}`);
    if (allowed.length !== 0) throw new Error(`state ${state} in ${fsmId} is not terminal`);
}
