// The L0/L1/L2 action safety gate (architecture/office-agent-1215.md). The
// gate is code-level: L2 actions are gated in agent.js regardless of the
// app's approval settings, and present a structured confirm block. Risk
// classification is derived from the tool registry, never trusted from the
// model output.

const RISKS = ['L0', 'L1', 'L2'];

export function classifyRisk({ changes, destructive, risk } = {}) {
    if (risk !== undefined && risk !== null) {
        if (!RISKS.includes(risk)) throw new Error(`invalid risk: ${risk}`);
        return risk;
    }
    const changesSomething = changes === undefined ? true : (typeof changes === 'function' ? changes() : !!changes);
    if (!changesSomething) return 'L0';
    if (destructive) return 'L2';
    return 'L1';
}

export function needsApproval(risk, mode = 'destructive', destructive = undefined) {
    if (risk === 'L2') return true;
    if (risk === 'L0') return false;
    if (mode === 'always') return true;
    if (mode === 'destructive' && destructive === true) return true;
    return false;
}

export function formatConfirmBlock({ action, targets, params, reversible } = {}) {
    if (!action) throw new Error('confirm block needs an action');
    const reversibleText = reversible ? 'reversible' : 'irreversible';
    const targetList = targets && targets.length ? targets.join(', ') : 'the open document';
    return [
        '[AWAITING CONFIRMATION]',
        'Action: ' + action,
        'Targets: ' + targetList,
        'Params: ' + JSON.stringify(params || {}),
        'Reversible: ' + reversibleText,
    ].join('\n');
}
