# Poseidon engineering handoff

**Snapshot:** 8 December 2026 · **Code baseline:** `e5ea7f6` · **Next milestone:** Step 3, reliable agent saves.

Poseidon is an offline-first assistant for one owner. A user can chat with a configured persona, ask questions about local notes, and use tools for contacts, reminders, and calendar events. The current engineering project adds delegated work. Our first target is a project review where one worker gathers evidence, another proposes priorities, and Poseidon presents the result and owns any approved action.

## What a teammate can use today

| Area | Current behavior | Where to start |
| --- | --- | --- |
| Chat and tools | Web chat and optional Telegram feed the backend. Routing selects a persona. The conversation graph calls the model, applies tool policy, pauses for approval when required, and records the turn. | [Router](../backend/app/agents/router.py) · [Runtime graph](../backend/app/runtime/graph.py) |
| Memory | Working memory holds conversation context. Episodic retrieval uses local embeddings. Facts use SQLite FTS5 with BM25 ranking. Procedural memory stores reusable skills. | [Memory engine and stores](../backend/app/memory/) |
| Brain | The user adds source notes to an Obsidian-readable vault. Brain builds linked topics and answers questions with retrieved passages and source references. Ordinary chat does not automatically search or file notes in Brain. | [Brain service and retrieval](../backend/app/brain/) |
| Models | Brain and episodic memory share the local `all-MiniLM-L6-v2` embedding model. First-run setup downloads it. The answer model is configured separately. Sending Brain content to a remote model requires explicit configuration. | [Setup and model settings](../README.md) |
| Agents | The Agents page creates and edits a persona's name, purpose, instructions, model preset, and tool list. Profiles live in `memory-store/agents/*.soul.md`. A connection test checks the provider. Supervisor delegation is still planned. | [Profile store](../backend/app/agents/profiles.py) · [Agents UI](../frontend/src/components/AgentView/) |
| Evaluation | An offline runner checks recorded answers, citations, approvals, and routing. An optional LLM judge gives a rubric score and reason. The 25-case queue still needs captured outputs and human review before reporting real-task quality. | [Eval guide](../backend/evals/README.md) · [Review queue](../backend/evals/REVIEW.md) |

## Changes leading into this milestone

- **Step 0 · Atlas baseline** (`690c518`). Fictional requirements, progress updates, a conflicting status note, and an unrelated private note give every contributor the same project-review task. The live single-agent answer and timing are still pending. [Baseline and reproduction notes](../backend/examples/orchestration/BASELINE.md)
- **Steps 1–2 · Definitions and tools** (`8ac008c`). Profiles have a validated definition, revision fingerprint, knowledge grants, and delegation settings. Existing personas retain direct use. New knowledge and delegation permissions default to off. `GET /agents/tools` lists nine executable local tools with read/write and approval metadata. Google Calendar and Slack appear as unavailable. Invalid tool assignments are rejected. [Definition](../backend/app/agents/definitions.py) · [Registry](../backend/app/tools/registry.py)
- **Early builder UI** (`e5ea7f6`). The tool picker reads that catalog and disables unavailable entries. Create/Edit already works for basic profiles. Runtime knowledge grants, safe previews, and supervisor controls are later milestones. [Agent API](../backend/app/api/agents.py) · [UI interaction test](../frontend/src/test/AgentView.test.jsx)

## Next change — Step 3

**User outcome.** Create Study Coach, assign it a local model and a calendar read tool, restart Poseidon, and reopen the same profile. If two editors open the same revision, the second editor learns that the first has saved a newer version.

| Change | Acceptance check |
| --- | --- |
| Validate the complete proposed definition and model choice before writing. Keep the tool catalog authoritative. | Invalid updates leave the last valid file and grants intact. |
| Save the soul file atomically and check its revision on edits. | An interrupted save preserves a complete profile. An edit based on an older revision receives a conflict. |
| Support disabled drafts and a configurable custom-agent limit. The proposed initial limit is ten. | Draft state survives reload. A disabled draft cannot be marked delegatable. The API and editor agree on the configured limit. |
| Preserve legacy persona files and existing direct selection. | Create, reload, edit, and reload again using a temporary agent directory. Verify instructions, model preset, tools, and knowledge settings. |

Start in the profile store and agent API linked above. Use the existing [definition tests](../backend/tests/test_agent_definitions.py) and [tool catalog tests](../backend/tests/test_tool_catalog.py). The current store writes files directly and caps custom agents at two. Its revision fingerprint supplies the starting point for stale-edit detection.

## Planned delivery after Step 3

| Steps | Change | What demonstrates completion |
| --- | --- | --- |
| 4–6 | Enforce permissions at execution. Give an isolated Knowledge worker read access to permitted Brain passages, episodes, and facts. | On Atlas, the worker cites accessible sources, flags the conflicting notes, excludes the private note, and leaves ordinary chat memory untouched. |
| 7–8 | Persist child tasks, results, checkpoints, budgets, and cancellation state. | Interrupt and resume a run. A completed child result is reused, and the remaining budget survives restart. |
| 9–10 | Let Poseidon select an enabled worker. Pass Knowledge findings and references to Planner, which orders next steps and marks uncertainty. | A greeting needs no worker. A project review shows two dependent tasks and a plan grounded in the returned evidence. |
| 11–12 | Connect worker proposals to the existing approval flow. Expose progress and cancellation. | The user sees the exact proposed action and arguments. Resuming an approved run cannot duplicate the action. |
| 13–15 | Add a safe persona preview, duplication, source grants, availability controls, and conversational drafting. | A user drafts Study Coach, inspects its tools and data access, tests it, then explicitly enables it for delegation. |
| 16 | Compare the team workflow with the single-agent baseline using equivalent evidence and model settings. | Report task completion, citation support, approval correctness, recovery behavior, calls, and latency. Investigate disagreements between human reviews and the LLM judge. |

**Future candidates beyond the first release** include web research with provenance, knowledge maintenance and verification, monitoring recurring tasks, and communication through Google Workspace, Google Calendar/Meet, or Slack. Each external connector needs a defined access scope and approval policy. Local calendar operations already work independently of Google. Coding sandboxes and external coding agents are outside the current orchestration milestone.

## Picking up the work

From a fresh clone, follow the repository setup guide. Use a temporary vault and database for tests and the fictional Atlas notes for demonstrations. Record the live baseline before measuring a change in quality. Keep provider credentials and personal notes out of shared fixtures. [Setup](../README.md) · [Atlas fixture](../backend/examples/orchestration/README.md)

**Suggested prompt for a teammate's coding agent**

> Read docs/team-spec.md and check the current commit against the documented baseline. For Step 3, trace one Create/Edit request from the Agents UI through the API to the soul file. Identify where full validation, atomic saving, and revision checks belong. Use the Step 3 acceptance checks to verify the change. Update the snapshot and milestone status when the behavior lands.
