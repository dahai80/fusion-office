// Declarative scenario skill packs (architecture/office-agent-1215.md):
// layer 2 of the 3-layer prompt assembly. A skill binds one role kernel +
// one execution FSM + tool whitelist + expert rubric; new scenarios are
// config, not new state machines. Packs are plain JS objects (no YAML dep)
// with the same shape the expert doc renders as YAML.

import { kernelPrompt } from './role-kernels.js';
import { EXECUTION_FSMS } from './fsm.js';

const SKILLS = new Map();

export function defineSkill(pack) {
    if (!pack || typeof pack !== 'object') throw new Error('skill pack must be an object');
    const skill_id = String(pack.skill_id || '').trim();
    if (!skill_id) throw new Error('skill pack needs a non-empty skill_id');
    if (!pack.role_kernel) throw new Error('skill pack needs role_kernel');
    kernelPrompt(pack.role_kernel); // throws on unknown kernel
    if (!pack.execution_fsm) throw new Error('skill pack needs execution_fsm');
    if (!EXECUTION_FSMS[pack.execution_fsm]) throw new Error(`unknown execution fsm: ${pack.execution_fsm} (known: ${Object.keys(EXECUTION_FSMS).join(', ')})`);
    if (!pack.io_contract || typeof pack.io_contract !== 'object' || !pack.io_contract.output_format) {
        throw new Error('skill pack needs io_contract.output_format');
    }
    if (!Array.isArray(pack.tool_whitelist) || pack.tool_whitelist.length === 0) {
        throw new Error('skill pack needs a non-empty tool_whitelist array');
    }
    const rubric = String(pack.domain_rubric || '').trim();
    if (!rubric) throw new Error('skill pack needs domain_rubric');
    const verifier = pack.verifier_skill ? String(pack.verifier_skill) : null;
    const entry = Object.freeze({
        skill_id,
        role_kernel: String(pack.role_kernel),
        execution_fsm: String(pack.execution_fsm),
        verifier_skill: verifier,
        io_contract: Object.freeze({ ...pack.io_contract }),
        tool_whitelist: Object.freeze([...pack.tool_whitelist]),
        domain_rubric: rubric,
    });
    SKILLS.set(skill_id, entry);
    return entry;
}

export function listSkills() {
    return [...SKILLS.values()];
}

export function getSkill(skillId) {
    return SKILLS.get(skillId) || null;
}

export function skillPrompt(packLike) {
    const pack = packLike && packLike.skill_id ? packLike : SKILLS.get(packLike);
    if (!pack) throw new Error(`unknown skill: ${packLike}`);
    const inputs = Array.isArray(pack.io_contract.required_inputs) ? pack.io_contract.required_inputs.join(', ') : '';
    const tools = pack.tool_whitelist.join(', ');
    return [
        `<scenario_skill skill_id="${pack.skill_id}" role_kernel="${pack.role_kernel}" execution_fsm="${pack.execution_fsm}">`,
        `<io_contract>`,
        inputs ? `Required inputs: ${inputs}.` : 'No required inputs declared.',
        `Output format: ${pack.io_contract.output_format}.`,
        'Persist new versions as artifacts under the skill\'s namespace; never overwrite finals.',
        `</io_contract>`,
        `<tool_whitelist>${tools}</tool_whitelist>`,
        `<domain_rubric>`,
        pack.domain_rubric,
        `</domain_rubric>`,
        `</scenario_skill>`,
    ].join('\n');
}
