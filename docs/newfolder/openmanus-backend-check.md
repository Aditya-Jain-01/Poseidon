# OpenManus backend comparison for the Poseidon wireframes

This source review compares upstream OpenManus, the OpenManusWeb fork, and the current Poseidon checkout. It is a design input based on source inspection.

## 1. Show recorded milestones in Activity

Upstream OpenManus has a bounded execution loop. Its planning flow records individual steps as not started, in progress, completed, or blocked. The OpenManusWeb fork documents a timeline beside chat and a view for workspace files. Poseidon can use the same idea of visible progress with its own vocabulary and event sources. [OpenManus agent loop](https://github.com/FoundationAgents/OpenManus/blob/main/app/agent/base.py#L105), [planning states](https://github.com/FoundationAgents/OpenManus/blob/main/app/flow/planning.py#L15), [web interface layout](https://github.com/YunQiAI/OpenManusWeb/blob/dev_web_app/app/web/README.md#界面说明).

Poseidon already returns chat trajectories and exposes a run trajectory endpoint. Assignment history separately exposes running, completed, failed, interrupted, or restricted outcomes. Show recorded operations such as “Review started” and “Review ready,” then link to the saved result. Use a worker checklist only in the planned supervisor wireframe. The current assignment request runs a single review and does not expose worker progress, cancellation, or checkpoint resume. [Chat response](../backend/app/api/chat.py#L35), [run trajectory](../backend/app/api/runs.py#L18), [assignment lifecycle](../backend/app/api/assignments.py#L82), [restart handling](../backend/app/main.py#L42), [assignment roadmap](agent-assignments-plan.md).

## 2. Put outputs within reach of the work that produced them

OpenManusWeb keeps workspace files available beside the task. Poseidon's equivalent is an optional Sources and Results panel inside the assignment, with a deep link from each finding to a cited passage. The source picker can already list eligible notes, and assignment history rechecks current access and flags changed content. A restricted assignment should display only the fact that access changed. [OpenManusWeb layout](https://github.com/YunQiAI/OpenManusWeb/blob/dev_web_app/app/web/README.md#界面说明), [assignment evidence and access checks](../backend/app/api/assignments.py#L34).

For capture, the wireframe can show “Saved” with a link to Brain, then “Summary ready” or “Source unavailable” independently. The current Brain source endpoint accepts a title and text. Screenshot storage, video content extraction, and background summaries are proposed capture work. The prototype should simulate those states with sample data. [Brain source contract](../backend/app/api/brain.py#L17), [capture wireframe plan](frontend-wireframe-plan.md).

## Backend dependencies to mark on the wireframes

| Current contract | Planned dependency |
| --- | --- |
| Assignment requests are deduplicated by UUID and validated against owner, agent, thread, question, and selected sources. Startup marks work interrupted. | Retry and resume need explicit semantics. Replaying an existing UUID returns the saved assignment, including an interrupted one. |
| Chat already has a user approval endpoint and records an approval outcome. | Assignment reminder proposals still need a link between the assignment, the exact proposed action, and its execution receipt. |
| Brain accepts text notes and can answer indexed questions. | Captures need a persistent original, status per processing stage, and evidence for any summary. |

[Assignment submission](../backend/app/api/assignments.py#L82), [chat approvals](../backend/app/api/chat.py#L154), [Brain API](../backend/app/api/brain.py#L57), [assignment delivery sequence](agent-assignments-plan.md).
