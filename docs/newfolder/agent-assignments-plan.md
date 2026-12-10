# From agent profiles to useful assignments

Implementation proposal · 9 December 2026

## Implementation progress

The first read-only review is available through **Agents → select profile → Give task**. Enable **Allow selection from my indexed notes** in the agent editor and scan the notes in Brain first. A user explicitly selects notes for each turn. The server saves the review and its cited passages in SQLite and rechecks current grants when it serves history. The assignment page provides its own thread view. The first version runs the review in the request and records interrupted work for manual retry after restart.

The live Atlas baseline, checkpoint recovery, worker delegation, reminder proposals, review comparisons, and scheduling remain on the roadmap below.

## What someone should be able to do

On Friday I open **Agents → Project Reviewer → Give task** and ask, “What is still open on Atlas, which updates disagree, and what should I do first?” I choose the project notes it can read. I get a short review with links to the passages behind each finding. I can ask a follow-up in the same thread or approve a reminder for one recommendation. The next Friday I can run the review again and see what changed.

Ship the first useful slice when a custom reviewer can answer once from selected notes and I can reopen its answer. Ship scheduled reviews only after a manual repeat review has proved useful. Use the existing Atlas fixture so the team can reproduce both the happy path and a misleading answer.

## Starting point

The current Agents page selects a card and displays its configuration. Create, Edit, and Test connection already have entry points. The editor submits the profile revision on edit, and the profile store checks it and replaces the file atomically. The older team handoff still lists this work under Step 3. Verify the other Step 3 acceptance checks against the checkout before building on it.

Ordinary chat already has agent routing, a conversation graph, tool policy, approvals, and checkpoints. Brain already searches local passages. Its retrieval entry point currently accepts the owner and question but has no selected-source parameter. An assignment therefore needs a permission-aware read path before it can promise “only these notes.” Keep existing direct chat available. A user-created Project Reviewer is the user-facing profile. Knowledge and Planner are internal workers available to the supervisor as orchestration lands.

Engineering entry points: [Agents UI](../frontend/src/components/AgentView/AgentView.jsx), [profile store](../backend/app/agents/profiles.py), [chat API](../backend/app/api/chat.py), [runtime](../backend/app/runtime/), [Brain retrieval](../backend/app/brain/retrieval.py), [Atlas baseline](../backend/examples/orchestration/BASELINE.md).

## UI and interaction design

| Surface | Interaction and design choice |
| --- | --- |
| Agents | Keep the current palette, fonts, cards, and Create button. Show name, purpose, latest assignment outcome, and **Give task**. New agents show **Try first task**. A waiting decision links straight to the proposal. Move provider checks and instructions under **Configure**. Give each action its own focusable control. |
| Assignment thread | Reuse the chat composer and transcript. Show the agent name and **Sources** beside the composer. Before submission, let the user narrow the agent's granted sources. State when no sources are selected. A follow-up stays bound to the same thread even after the user selects another card. |
| Review result | Lead with the highest-priority finding. Group the rest under conflicting evidence, missing information, and next steps as applicable. Each citation opens the supporting passage. Show both sides of a conflict. If a note has changed since the review, identify the cited version or mark it as changed. |
| Activity | Show one row per assignment with its latest meaningful event, last update, and available action. Expand to see worker names, sources consulted, and outcomes. Use **Cancel**, **Resume**, or **Retry** only where the backend supports that transition. |
| Review decision | Present the exact reminder text, due date, timezone, and target before **Approve** or **Decline**. Editing the proposal requires a fresh approval. The thread shows the resulting reminder or the reason execution stopped. |
| Routine | Offer **Run again** on a completed review. Then offer **Save as routine** with scope, cadence, timezone, and notification preference. Show last outcome, next due time, and **Pause** together. |

Keep everyday use in the thread. On narrow screens, put sources and activity in dismissible panels. Restore focus to the invoking control when a panel closes. Announce status changes to screen readers and use text for every status. Distinguish “no matching evidence,” “no permission,” and “model unavailable” without revealing titles of inaccessible notes. Preserve the user's draft when setup or generation fails.

## System design

Use the existing React client, backend, local SQLite storage, and conversation runtime. Start with a queryable assignment record linked to the existing thread and checkpoint. The checkpoint resumes execution. The assignment record answers “what happened to my task?” The React client reads that record after reload. Poll active assignments initially and stop polling terminal states.

```text
Agents card → bound thread → assignment + effective grants
                               ↓
                  direct reviewer or supervisor
                               ↓
              Knowledge → cited evidence → Planner
                               ↓
                     result in original thread
                               ↓ if the user wants a reminder
                  exact proposal → approval → local tool
```

| Record | What to keep and why |
| --- | --- |
| Assignment | Owner, thread, agent ID and definition revision, request ID, task text, model choice, grants at start, status, checkpoint reference, timestamps, result or actionable error. A unique owner/request key makes a double submit return the same assignment. |
| Worker task | Parent assignment, role, dependency, attempt, budget consumed, status, structured result. Knowledge returns findings with source and passage references. Planner returns ordered actions with evidence IDs and uncertainties. Persist completed child results for restart. |
| Action proposal | Reuse the approval store. Link the assignment to an immutable tool name and normalized arguments, decision, and execution receipt. For local reminders, persist the effect and receipt atomically or enforce a unique operation key in the reminder store. |
| Routine | Owner, agent, saved instructions and source selection, schedule, timezone, last successful assignment, and next occurrence. A unique routine/occurrence key prevents duplicate scheduled starts. |

Proposed API additions are start, list, and read assignment, followed by cancel and retry when those operations exist. Start returns an assignment ID and thread ID. Reuse the current approval endpoint. Authorize every read and action against the owner. Store source IDs and passage/version references where possible. Recheck grants when opening evidence or resuming a run. If access has narrowed, invalidate affected intermediate results and withhold affected historical content. Keep worker scratch context out of everyday chat memory.

Suggested lifecycle: queued → running → completed, waiting for approval, failed, or cancelled. Approval resumes execution, decline records the decision and preserves the review. After restart, reclaim interrupted work from the last committed checkpoint. An uncertain write outcome must be reconciled against the receipt before any retry. A cancellation request prevents further tool calls and reports any effect already committed.

## Delivery sequence

Each row is a separately reviewable change. The step numbers in parentheses refer to the existing orchestration roadmap. Direct assignment usability comes first. Routine scheduling extends that roadmap after the core workflow works.

| Order | Implementation and user value | Acceptance check |
| --- | --- | --- |
| 0. Establish the comparison (Steps 0–3) | Verify profile persistence, stale edits, and legacy direct chat. Capture a single-agent Atlas review using the four permitted notes, recording the model, prompt, citations, call count, and elapsed time. | A teammate can reproduce the input. Mark the live comparison pending until a real model response exists. |
| 1. Select evidence safely (Steps 4–5, bring forward source picker) | Add a source picker to the reviewer. Intersect owner access, profile grants, and task selection before ranking passages. Enforce tool grants at dispatch. Default facts and episodes off for this review. Respect existing remote-model consent. | Ask about a phrase present only in the private fixture note. It appears in neither retrieval candidates sent to the model nor citations, previews, or activity. Revoking a previously selected note takes effect. |
| 2. Deliver one review (Step 6, minimal persistence from 7) | Wire Give task to an explicitly bound thread. Save the assignment before running the read-only reviewer. Return a cited review through the existing transcript. Add the latest assignment link to the card. | Create a custom reviewer, select notes, submit, open two citations, reload the app, reopen the same result, and ask a follow-up. Switching cards cannot redirect the task. |
| 3. Make interrupted work recoverable (Steps 7–8, activity from 12) | Add lifecycle transitions, retry/cancel, bounded model and tool calls, and checkpoint recovery. Show meaningful milestones and errors in Activity. | Stop the backend during retrieval, restart, and continue the same assignment. Double submit produces one assignment. A failed model call offers a recoverable state and preserves the request. |
| 4. Delegate the compound review (Steps 9–10) | Supervisor routes a lookup directly to Knowledge. For a project review, Knowledge returns scoped evidence first, then Planner uses those IDs to prioritize. Limit the first release to one delegation level. | Atlas conflict cites both authorized notes. Missing evidence stays explicit. A simple lookup skips Planner. Restart between workers reuses the completed evidence task subject to current grants. |
| 5. Apply one approved action (Steps 11–12) | Connect a proposed local reminder to the existing approval flow. Only the supervisor dispatches the approved write. Show a receipt in the thread. | Decline creates zero reminders. Approve creates one. Double click, restart after write, and retry still produce one. A changed due date invalidates the prior decision. |
| 6. Repeat the job by hand | Add Run again. Start a fresh assignment linked to the previous successful review, retrieve current evidence, and summarize newly opened, resolved, or still uncertain findings. | Change one Atlas progress note and rerun. The new result identifies that change, links its evidence, and preserves the prior review. Changed source scope is disclosed in the comparison. |
| 7. Schedule a proven routine | Add Save as routine, pause, and a local due-job runner. Default to running while the backend is available. On reopening after missed occurrences, run one catch-up review and identify the gap. Notify on material changes, errors requiring intervention, or approval requests. | Two scheduler ticks create one occurrence. A paused routine stays paused across restart. A missed Friday run follows the displayed catch-up rule. Scheduled writes still require approval. |

## Release decision

Use scripted tools and model responses for repeatable permission, restart, deduplication, and UI tests. Use a real configured model for answer quality. Evaluate against the human-written Atlas expectations and then a small set of owner-reviewed project tasks. Run direct and delegated reviews with the same model, inputs, grants, and budget ceiling. Record task completion, citation support, conflicts found, unsupported claims, model calls, and latency. An optional LLM judge can provide a second opinion on answer quality. Use deterministic checks for access, approvals, and duplicate writes.

For the first pilot, ask someone to create a reviewer, get one supported answer, open its evidence, and find it again the next day without coaching. Record where they hesitate and whether they use the result to make a decision. Enable delegation by default for compound reviews only when the comparison shows a useful improvement at acceptable cost. Enable routines after a user chooses to repeat the manual workflow. Keep external connectors and additional agent types for later feedback.
