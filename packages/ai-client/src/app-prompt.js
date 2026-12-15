// App prompt assembly: Layer 1 kernel + Layer 2 app skill + the app-specific
// working block (architecture/office-agent-1215.md). One call per app at
// module load: SYSTEM_PROMPT = buildAppPrompt(...).system, and the same
// call's promptVersion/skillId feed createAgent for trace segmentation.
// Deterministic: same pack in, same bytes out (radix-cache friendly).

import { kernelPrompt, ROLE_KERNELS } from './role-kernels.js';
import { defineSkill, skillPrompt } from './skills.js';

export function buildAppPrompt({ skill, appBlock }) {
    const pack = defineSkill(skill);
    const version = ROLE_KERNELS[pack.role_kernel].prompt_version;
    const parts = [kernelPrompt(pack.role_kernel), skillPrompt(pack)];
    if (appBlock && String(appBlock).trim()) parts.push(String(appBlock).trim());
    return {
        system: parts.join('\n\n'),
        promptVersion: `${pack.role_kernel}@${version}`,
        skillId: pack.skill_id,
    };
}
