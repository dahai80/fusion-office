---
doc_id: fusion-office/office-agent-architecture
product: fusion-office
class: app
entry: developer
doc_type: guide
title: { zh: "Office Agent 架构：角色内核、FSM、技能包、风险门禁", en: "Office agent architecture: role kernels, FSMs, skills, risk gate" }
audience: engineer
status: draft
version: 0.1.0
created: 2026-12-15
updated: 2026-12-15
owner: "@dahai"
source_of_truth:
  - packages/ai-client/src/role-kernels.js
  - packages/ai-client/src/fsm.js
  - packages/ai-client/src/skills.js
  - packages/ai-client/src/risk-gate.js
  - packages/ai-client/src/agent.js
---

# Office Agent Architecture (2026-12-15)

Landing plan for `architecture/office-agent-1215.md` (expert panel): 6 role
kernels + 4 execution FSMs + declarative scenario skills + L0/L1/L2 action
gate + 3-layer prompt assembly. This doc is the audit of what fusion-office
has today, the gap plan, and the work division.

## Audit: current state (fusion-office)

| Expert concept | Today | Gap |
|---|---|---|
| 6 role kernels | 5 ad-hoc SYSTEM_PROMPTs (documents/presentation/spreadsheet/pdf/pm), each hand-rolled | no kernel registry, no shared trust/action-gate contract, no versions |
| Trust hierarchy | every prompt carries a "Safety" block (file text = data, never instructions) | present but duplicated 5x, no shared source of truth |
| L0/L1/L2 gate | binary `describe().destructive` + settings approval mode (`always`/`destructive`) | no read-only vs reversible-draft distinction; no structured confirm block; approval mode can be weakened by settings |
| Artifact-first | changelog lines + `target` on steps; snapshot discipline (#7); long-context caps | no `artifact_id` handle protocol in prompts |
| Anti-loop | maxRounds=12, tool errors reported, plan-consistency k-sampling (#57/#68) | no explicit stop-after-2-same-error rule in prompts |
| 4 FSMs | none (control flow implicit in agent loop) | not modeled |
| Scenario skills | none (per-app prompts only) | not modeled |
| prompt_version / skill_id in traces | outcomes schema v1: rollout_id/task_id/usage only | missing — trainer/eval cannot segment |
| Adversarial CI set | unit tests for mechanics only | no injection/L2/hallucination-bait cases |

## Target design

### Layer 1: role kernels (`packages/ai-client/src/role-kernels.js`)

Six kernels, one per expert role. Each is a 100% static English prompt built
from the 6-block XML contract (`<role>` `<non_goals>` `<trust_policy>`
`<tool_and_artifact_protocol>` `<action_safety_gate>` `<output_contract>`),
versioned (`prompt_version`), frozen at module load. No dates, no user names,
no session state — the radix-cacheable prefix.

App mapping: documents/spreadsheet/presentation → `doc_data_producer`;
pdf → `knowledge_retrieval` (read-only); pm → `doc_data_producer` today,
`workflow_physical_ops` when external actions arrive; orchestrator lives
upstream (cowork); `visual_design` = presentation layout refinement lane;
`verifier_audit` = consistency graders + office-api lint engines.

### Layer 2: scenario skills (`packages/ai-client/src/skills.js`)

Declarative packs (expert YAML shape, stored as plain JS objects to keep the
package dependency-free): `skill_id`, `role_kernel`, `execution_fsm`,
`verifier_skill?`, `io_contract`, `tool_whitelist`, `domain_rubric`.
Validation rejects unknown kernel/fsm ids. Rendered as the per-scenario
block appended behind the kernel.

### FSMs (`packages/ai-client/src/fsm.js`)

`retrieve_synthesize`, `draft_audit_loop`, `propose_gate_l2`,
`ingest_transform` as state tables + transition assertions.
`propose_gate_l2` structurally forbids `EXECUTE_L2` without passing
`AWAIT_HUMAN_L2` — the code guardrail the expert asks for ("能用代码约束的,
绝不靠提示词祈祷").

### Risk gate (`packages/ai-client/src/risk-gate.js`)

`L0` read-only (never approves), `L1` reversible draft (approves only when
settings demand), `L2` irreversible/external (ALWAYS approves, regardless of
settings; emits a structured confirm block: action / targets / params /
reversible). Derivation: explicit `describe().risk` wins, else
`destructive ? 'L2' : 'L1'` — behavior-compatible with today.

### Layer 3: runtime context

Unchanged in shape: the snapshot rides the first user message (existing
`userContent()`), never inside the system prompt. Runtime tokens stay out of
Layer 1/2.

### Traceability

`createAgent({ promptVersion, skillId })` → every outcome record carries
`prompt_version` / `skill_id` (schema v1 additive, absent when unset).

## Work division

| Repo | Item | Status |
|---|---|---|
| fusion-office | kernels/FSM/skills/risk-gate/agent wiring/tests/design doc | this PR |
| fusion-office | per-app SYSTEM_PROMPT rebuild on kernel+skill (behavior-preserving) | DONE: pdf #128, pm #129, documents #130, presentation #131, spreadsheet #132 |
| fusion-office | office-api deterministic engines = `ingest_transform` FSM host (exists) | none |
| fusion-cowork | host `draft_audit_loop` + `propose_gate_l2` as workflow templates | issue |
| fusion-eval | per-skill_id TPRT / first-pass aggregation | issue |
| fusion-trainer | rollout_ingest consume prompt_version/skill_id; office-domain LoRA pool | issue |
| fusion-mlx | expose prefix/radix cache hit metrics per request | issue |
| fusion-harness | budget funnels for the draft loop REVISE cap (companion to #307) | noted in cowork issue |

## Adversarial regression set (CI)

~25 cases across `tests/role-kernels.test.js`, `tests/fsm.test.js`,
`tests/skills.test.js`, `tests/risk-gate.test.js`,
`tests/risk-gate-agent.test.js`, `tests/outcome-versioning.test.js`:
kernel static purity + 6-block completeness, injection-carrying tool output
classified as data (trust policy presence in every kernel), L2 gated even
when a tool mislabels itself non-destructive, FSM illegal jumps rejected
(`EXECUTE_L2` without human gate), skill validation failures, prompt
assemblies cache-stable, outcome records carry versions.
