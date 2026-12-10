# Poseidon: agent orchestration and custom Agent Builder

Date: 28 November 2026
Status: execution started. Step 0 fixture and existing-path checks are recorded in `Poseidon/backend/examples/orchestration/BASELINE.md`; live local-model baseline remains pending. Step 1 definition and legacy-read validation are implemented. Step 2 tool catalog and grant validation are implemented; model availability validation and revisioned writes remain in Step 3. Steps 3–16 are pending.

This replaces the earlier fixed three-agent proposal with a configurable team. Poseidon remains the supervisor; Knowledge and Planner are the first built-in workers. Users can create additional specialists using the same execution module and registered tools.

## What we are building

A user can ask Poseidon: “Review my project's requirements, progress notes and past decisions. Show what is incomplete or contradictory, propose the next steps, and help me continue tomorrow.” The supervisor delegates evidence gathering to Knowledge and prioritization to Planner. It presents a source-backed assessment, records only the decisions the user accepts, and proposes reminders or other supported actions for approval. On the next session it uses the saved decisions and task state to continue. A restarted run must not duplicate an approved action.

This is the **flagship workflow**, not a claim about current behavior. It demonstrates why separate workers, durable state and approvals are useful. It does **not** require Poseidon to inspect arbitrary repositories, edit code, execute shell commands or connect to GitHub; those capabilities belong to a separate coding/connector scope. “Requirements” and “progress” here are notes the user has placed in Brain.

The engineering claim to test is that **Knowledge owns evidence and provenance, Planner owns dependencies and priority, and the supervisor owns decisions and effects**. If the measured team path gives no quality or reliability gain over the current single-agent path on these tasks, retain the simpler path for those tasks. Agent count is not a success metric.

Poseidon should grow into a reliable agent execution platform. The first release proves one compound workflow. Additional specialists and workflows are candidates to evaluate after that release, rather than prerequisites for it.

A user can also create a Study Coach, Meeting Assistant, or another specialist by choosing its purpose, instructions, available tools, and knowledge access. The specialist can be used directly or made available to the supervisor.

All agents can share the same installed local model. Creating an agent stores configuration; it does not train or download a new model. Remote models remain an explicit configuration choice. No automatic cloud fallback.

## A few terms before starting

- **Definition:** the saved instructions, tools and access settings describing an agent.
- **Run:** one execution of a request. Running the same agent twice produces two runs.
- **Supervisor:** the agent responsible for the user request and deciding which specialists to call.
- **Worker:** a specialist carrying out one delegated task and returning its result to the supervisor.
- **Snapshot:** the configuration copied at run start so edits do not change an in-progress task unexpectedly.
- **Checkpoint:** saved execution progress used when resuming interrupted work.
- **Grant:** permission to use a particular tool or read particular information.

The dependency chain is: **define an agent ? save it ? enforce access ? run one worker ? persist its task ? let the supervisor delegate ? combine workers ? build the editor ? measure results**. Each arrow adds one new behavior to something already working.

## Build sequence: one working behavior at a time

Read this section in order. The design reference later in the document explains the rules in more detail. Every step below is pending. Finish a step's check before starting the next; later steps assume the earlier behavior works.

Use one running example throughout: **compare project requirements, progress updates and previous decisions; propose a prioritized next step; record the accepted decision and schedule a follow-up if requested**. The Knowledge worker finds and reconciles evidence. The Planner worker turns the findings into an ordered plan. The supervisor owns the conversation and approved writes. After this works, create a Study Coach through the same machinery. The study agent proves that custom agents reuse the architecture.

The demo grows with the implementation: first answer one evidence question, then delegate one worker, then combine two, then persist an accepted decision, then resume a paused action and continue in a new conversation. Do not present the last scene as complete until every earlier scene works.

For each step: write a small behavior test, implement enough to pass it, run the affected existing tests, and inspect the result. Use scripted model responses for repeatable runtime tests. Use the real local model at the marked demo points. Keep all development data in an isolated temporary vault/database.

### Step 0 — Establish what works today

**Progress (28 November):** fictional Atlas fixture and expected findings created; 48 selected backend tests passed; current request path recorded. See [the baseline record](../../../Poseidon/backend/examples/orchestration/BASELINE.md). The real single-agent answer and timing remain pending because no local Ollama server was reachable.

**Why first:** we need a reference for detecting regressions and measuring whether delegation helps.

**Do this:**
1. Run the relevant existing agent, tool-policy, approval, memory and Brain tests; record pre-existing failures separately.
2. Trace one request through routing, context hydration, model call, tool execution and final memory recording.
3. Create a small test fixture: original requirements, a newer progress update, an earlier decision, one deliberately contradictory status note, and an unrelated private note. Add a task or reminder only for the later action scene. Write down which source supports each expected conclusion.
4. Run “What remains unfinished in this project, and what should I do next?” using the current single-agent path. Save its output, model/configuration, calls and timing.

**Files to inspect:** `agents/router.py`, `runtime/graph.py`, `agents/qa_agent.py`, existing `backend/tests/` and evaluation runner. Backend paths below are under `backend/app/` unless stated otherwise.

**Check before moving on:** we can explain and reproduce the current request path; the sample data and baseline report are saved outside real user memory.

**What exists now:** a baseline and one concrete example that every following step will improve.

### Step 1 — Define what an agent configuration contains

**Progress (28 November):** `agents/definitions.py` now validates agent identity, model preset, tool ID syntax, explicit Brain/fact/episode grants, enabled/delegatable state, and source-file revision. SoulStore reads old files through it with no new knowledge or delegation access by default. A legacy edit preserves those fields. Agent/runtime/Brain/evaluation checks: 56 passed. Tool catalog membership and model availability are steps 2–3, so the full Step 1 gate is not claimed complete yet.

**Why now:** the runtime and editor need one agreed format for an agent.

**Do this:**
1. Add an `AgentDefinition` model with identity, purpose, instructions, model reference, tool IDs, knowledge grants, availability and revision.
2. Define Brain grants explicitly as none, all owned sources, or selected source IDs. Empty selection grants nothing. Facts and episodes have separate grants.
3. Validate names, IDs, field lengths, known model references and availability combinations. A disabled draft cannot be delegated to.
4. Map old persona files into this format with documented compatibility defaults. Preserve existing direct use; delegation starts disabled for existing custom agents.

**Files:** proposed `agents/definitions.py`; existing `agents/profiles.py` and request models in `api/agents.py`.

**Check:** a valid Study Coach definition loads; malformed grants and IDs fail with useful errors; existing persona files still load.

**What exists now:** a precise definition of an agent, with no execution changes yet.

### Step 2 — Describe the tools that actually exist

**Progress (28 November):** `/agents/tools` now returns the reviewed local tool catalog with labels, read/write classification, approval tier, availability, and prerequisites. Google Calendar and Slack are shown explicitly as unavailable connector placeholders, not executable tools. SoulStore rejects unknown, unavailable, and wildcard tool grants for custom agents before create/update writes; manually edited soul files with invalid grants are not loaded. The existing Agents router supplies authentication to the catalog endpoint. Focused agent/tool/API tests: 31 passed. Runtime tool enforcement remains Step 4.

**Why now:** users and models must select real capabilities, and later checks need to know which tools can write.

**Do this:**
1. Extend registry metadata with a label, description, read/write classification, availability and prerequisites where missing.
2. Add a catalog operation through the existing tool module, and expose it to the editor through an authenticated endpoint.
3. Validate saved agent tool IDs against the catalog. An unavailable connector is visible as unavailable and cannot become an executable grant.
4. Treat unclassified tools conservatively; do not infer read-only behavior from a tool name.

**Files:** `tools/registry.py`, `tools/access.py`, `api/agents.py`.

**Check:** catalog lists installed tools; an invented tool ID is rejected; write tools are distinguishable from reads.

**What exists now:** the backend data needed for a trustworthy tool picker.

### Step 3 — Save, edit and reload a valid custom agent

**Why now:** make the configuration useful before building delegation around it.

**Do this:**
1. Route existing create/edit operations through the validated definition and catalog.
2. Keep `.soul.md` as the current definition; save atomically and reject stale revisions on concurrent edits.
3. Make the two-agent limit configurable, with a proposed initial limit of ten saved custom agents.
4. Create Study Coach through the existing endpoint, reload the store and inspect the returned definition.
5. Support disabled drafts and non-destructive disabling. Active-run deletion protection will be added when task records exist.

**Files:** `agents/profiles.py`, `api/agents.py`, configuration module and definition tests.

**Check:** create → restart/reload → edit → reload preserves instructions and grants. Duplicate IDs, stale edits and invalid tool assignments fail cleanly. Existing direct-agent tests pass.

**What exists now:** user-created personas stored reliably, ready for a UI later.

### Step 4 — Enforce the agent's permissions during execution

**Why now:** storing selected tools is only useful if execution respects them.

**Do this:**
1. Resolve a definition snapshot when a run starts. This is a frozen copy of the configuration for that run.
2. Use the snapshot and current revocations to derive effective tools both when building model schemas and immediately before executing a call.
3. Introduce trusted execution modes: direct, delegated worker and test. Worker/test modes exclude writes, delegation and agent-management operations.
4. Enforce owner identity and grants in backend code; never accept them as authority from model arguments.
5. Keep existing approval checks for direct-mode writes. Disabling or revoking access blocks subsequent calls; adding access affects future runs.

**Files:** `tools/access.py`, `tools/policy.py`, `runtime/state.py`, `runtime/graph.py`.

**Check:** a scripted model asks for an unassigned tool and is denied; a worker asks for an assigned write tool and is denied; a permitted direct write still uses existing policy.

**What exists now:** tool choices have enforceable meaning.

### Step 5 — Give a worker controlled access to knowledge

**Why now:** our first specialist needs a real job it can perform safely.

**Do this:**
1. Add retrieval-only tool handlers for Brain passages, episodic evidence and facts using existing retrieval modules.
2. Apply owner and source grants before ranking and returning passages. Use the existing embedding model and fact search.
3. Return bounded excerpts with stable references and freshness metadata. Let the worker produce the answer from those excerpts.
4. Keep index maintenance in the trusted preparation path. Report missing embeddings or inaccessible/stale sources explicitly.
5. Add deterministic citation checks: every cited ID must be among the excerpts actually provided, and each cited source must remain accessible. Mark factual support that cannot be established by those checks for separate review or optional judge evaluation.

**Files:** proposed `tools/builtins/knowledge.py`, existing `brain/retrieval.py`, `brain/service.py` and `memory/` retrieval code.

**Check:** the project note is returned, the excluded private note is never returned, and a request with no accessible evidence returns an empty result. Verify owner filtering and deleted-source handling.

**What exists now:** useful evidence tools with controlled access, callable without a supervisor.

### Step 6 — Run one isolated Knowledge worker

**Why now:** prove one specialist works before introducing coordination.

**Do this:**
1. Add `WorkerResult` and evidence/proposal contracts. Validate output; use a bounded repair attempt for malformed output, then fail clearly.
2. Add an internal worker entry point around the existing graph. Supply task context, the definition snapshot and effective tools.
3. Compose runtime rules, persona and task in one place. Fix persona injection so it preserves that composed prompt.
4. Skip ordinary unrestricted context hydration. Supply only permitted evidence/context.
5. Return an internal result without calling normal `record_turn()` or triggering memory consolidation.
6. Add the Knowledge template without overwriting existing user definitions; invoke it explicitly in a test.

**Files:** `runtime/graph.py`, `runtime/state.py`, `agents/qa_agent.py`, proposed `orchestration/contracts.py`, built-in template installation path.

**Check:** ask “Which requirements remain unfinished?” and receive cited findings. The worker must surface the contradictory status note with its provenance instead of silently picking a side. Verify zero user-memory writes and denied write/delegation attempts. Run this once with the real local model.

**What exists now:** one functioning specialist. Its invocation is still internal; chat delegation comes later.

### Step 7 — Persist delegated task identity and results

**Why now:** the parent needs to know which task ran and whether its result already exists after a restart.

**Do this:**
1. Add a migration for task records and root budget records using existing migration conventions.
2. Record root, parent and child IDs, input hash, agent snapshot, state and result. Give each child its own checkpoint thread.
3. Make repeated `(parent_run_id, delegation_call_id)` requests resolve the same task; reject changed arguments for that identity.
4. Implement transactional claim and result persistence. Never hold a write transaction during inference.
5. Add active-reference checks to definition deletion; completed tasks keep their historical snapshot.

**Files:** `storage/migrations.py`, proposed `orchestration/store.py` and `orchestration/service.py`.

**Check:** create a task, reopen the database and read it; replay returns the same child ID; a persisted completed result is reused. Changed input under an existing identity fails.

**What exists now:** durable bookkeeping for one worker task.

### Step 8 — Bound a whole request and make it recoverable

**Why now:** model-driven delegation must not multiply work without a shared limit.

**Do this:**
1. Reserve model/tool/delegation budget before work starts; persist consumption including failures and retries.
2. Enforce one active child, one delegation level and the initial limits in the contract reference below.
3. Recover a queued task, a checkpointed child and a completed-but-undelivered result without creating another child.
4. Deliver results with stable message IDs so parent replay does not append duplicate results.
5. Add cancellation and deadlines to the internal interface. Stop new work and mark unresolved synchronous operations honestly.
6. Keep delegation recovery under task records; retain the existing uncertain-effect rules for normal write tools.

**Files:** orchestration module, runtime integration and focused recovery tests.

**Check:** inject a crash at each persistence window, reopen the runtime and resume. Budgets do not reset. Cancellation prevents further scheduling and writes. A worker cannot delegate.

**What exists now:** a bounded, recoverable worker execution path ready for the supervisor.

### Step 9 — Let the supervisor choose and call a worker

**Why now:** we can safely connect the model's delegation decision to the worker executor.

**Do this:**
1. Expose enabled worker names and short descriptions to the supervisor.
2. Add a supervisor-only `delegate_task` operation accepting a target ID and bounded task input.
3. Validate the target and resolve trusted identity, snapshot and permissions on the backend.
4. Run the child through the orchestration module and return the typed result as an observation to the supervisor.
5. Route ordinary team-mode requests to the supervisor behind a feature flag. Preserve explicit direct selection; keyword routing must not bypass team mode.

**Files:** `agents/router.py`, `runtime/graph.py`, orchestration module and existing chat ingress.

**Check:** a Brain question causes a Knowledge task and a cited supervisor answer; a greeting causes no child; an invented or disabled agent is rejected.

**What exists now:** the first complete supervisor → worker → supervisor workflow in chat.

### Step 10 — Add Planner and pass findings between tasks

**Why now:** a second worker proves that coordination can combine distinct capabilities.

**Do this:**
1. Add Planner using the same definition format and worker runtime, with permitted read access to task/reminder data when relevant.
2. Give it a result contract containing ordered next steps, dependencies, uncertainties, missing inputs and proposed actions.
3. Have the supervisor pass Knowledge findings and citations to Planner. Persist dependency IDs and reject unfinished dependencies.
4. When evidence conflicts, require Planner to mark the affected step uncertain. When a read fails, return a partial plan or ask for missing information; do not invent completion status or dates. Replan after the supervisor receives corrected evidence.

**Files:** Planner template, orchestration dependency validation and compound-workflow tests.

**Check:** the project review uses both workers in sequence; Planner receives the relevant findings and identifies an unfinished item. A conflicting note produces an explicit uncertainty. Correcting that note changes the proposed priority without modifying task data during planning. If a task read fails, the result is partial and the supervisor can retry or ask for clarification within its existing budget.

**What exists now:** a useful two-specialist workflow. No separate Planner execution engine is needed.

### Step 11 — Turn a proposal into an approved action

**Why now:** this completes the useful action, beyond producing a plan.

**Do this:**
1. Let the supervisor validate proposed action types and arguments against registered tools and the user's request. Identify which existing tool can record the accepted decision; if no suitable durable decision-write exists, add a narrowly scoped built-in operation using existing Brain or memory storage before claiming this scene works.
2. Invoke the existing write-tool path with the supervisor's grants. A worker result does not count as authorization.
3. Display concrete approval details when policy requires approval; persist/resume using the existing approval mechanism.
4. Recheck cancellation and revoked permissions before execution. Record final user conversation output once at the root.

**Files:** supervisor instructions, runtime approval integration and compound approval tests.

**Check:** accept a decision and request a follow-up reminder. Verify the accepted decision appears in the next session through the normal memory/Brain retrieval path. Approve the reminder where required, restart/resume, and verify one durable effect. Denial produces no effect. A read-only review creates neither decision nor reminder.

**What exists now:** the project review can research, plan, record an accepted decision, and take an authorized action that remains visible the next day.

### Step 12 — Make the team's work visible and cancellable

**Why now:** the backend behavior is real, so the UI can show actual state.

**Do this:**
1. Expose owner-checked task-tree inspection and cancellation through run endpoints.
2. Show worker name, goal, status, elapsed time, tool activity, sources, errors and proposals.
3. Use polling initially. Refresh/reconnect reconstructs the view from durable records.
4. Surface partial results and failures distinctly; do not label the whole request successful when required work failed.
5. Include an explicit task dependency view so the user can tell which worker result informed each proposed step.

**Files:** `api/runs.py`, existing frontend run API/trace views and `components/AgentView/` where appropriate.

**Check:** watch both workers run, cancel a task, reload the page and see the correct state. A different owner cannot inspect a child by guessing its ID.

**What exists now:** an understandable, inspectable multi-agent feature.

### Step 13 — Add a safe agent test operation

**Why now:** the builder needs a way to check a persona before enabling it.

**Do this:**
1. Accept a validated draft and sample question through an authenticated test endpoint.
2. Execute it with the same worker runtime in read-only test mode, with scoped grants and a bounded budget.
3. Keep test traces identifiable and separate from user conversation memory. Do not enable the definition as a side effect.
4. Return answer, tool activity, citations and validation errors for inspection.

**Files:** `api/agents.py`, agent definition validation and existing worker runtime.

**Check:** test Study Coach before saving/enabling; it reads only selected notes and cannot create a reminder even if its direct-mode definition includes a write tool.

**What exists now:** a reusable backend preview operation for any persona.

### Step 14 — Build the manual Agent Builder UI

**Early UI work (28 November):** the Agents page now uses a compact agent-card layout with working Create/Edit profile dialogs and a picker backed by `/agents/tools`. This is only the current persona editor: source grants, disabled drafts, duplicate, safe preview, stale-edit handling, and delegated-agent controls still depend on steps 3–4 and 13–14. Do not present the full Agent Builder as complete yet.

**Why now:** the editor can use working save, catalog and test operations.

**Do this:**
1. Add Create/Duplicate/Edit to Agents and a shared editor reused by Settings.
2. Add purpose/instructions fields, real tool picker, source grants, existing model selector and availability controls.
3. Show direct versus delegated capabilities clearly. Saving a draft leaves delegation disabled.
4. Connect Test to step 13 and show its real output before enabling.
5. Support stale-edit conflicts and unavailable tools without silently dropping configuration.

**Files:** `frontend/src/components/AgentView/`, `pages/Settings/`, `api/agents.js` and `context/AgentContext.jsx`.

**Check:** create Study Coach through the UI, reload, test it, enable it, and ask a suitable question through Poseidon. Supervisor selects it using the same path as Knowledge/Planner. Saving requires no new model download.

**What exists now:** user-created agents work end to end without file editing.

### Step 15 — Let conversation draft a new agent

**Why now:** natural-language creation can reuse the validated editor flow.

**Do this:**
1. Provide a bounded model call with the user's description, catalog and definition schema.
2. Validate its output and open it as an editable draft in the same builder.
3. Require the user's save/enable action; generation cannot grant privileges or run tools.
4. Explain unavailable integrations and malformed output. Use the configured model without cloud fallback.

**Files:** `api/agents.py`, definition module, provider adapter and shared frontend editor.

**Check:** “Create a study coach using my exam notes” produces a reviewable draft; asking for a nonexistent connector does not invent an executable tool.

**What exists now:** both manual and assisted agent creation use one configuration path.

### Step 16 — Measure the finished feature and release it

**Why last:** earlier steps verify individual behaviors; now measure the complete workflow against step 0.

**Do this:**
1. Expand the initial fixture into twenty human-reviewed cases covering simple requests, conflicting requirements/progress, old versus new decisions, planning dependencies, combined tasks, custom agents, missing evidence, failed reads and recovery.
2. Extend the existing eval runner with worker selection, dependencies, citations, proposal and action checks. Run the same cases/model/tool conditions through baseline and team modes.
   Include citation-ID validity, retrieved-source relevance judged against human labels, unsupported-claim review, conflict detection, approval correctness, and crash recovery. For each case distinguish task success from an answer that merely sounds fluent.
3. Measure correctness, latency, model/tool calls and provider-reported tokens. Do not invent usage metrics when unavailable.
4. Use the optional LLM judge for answer quality and investigate disagreements with human reviews. Deterministic tests own permission and side-effect checks.
5. Add deterministic release gates. Set judge thresholds only after calibration; advisory scores alone do not currently fail the runner.
6. Run a real offline smoke demo across two conversations, update README/DESIGN/PRODUCT with delivered behavior and measurements, and record the project-review + custom-agent demo. Show a real interrupted/approved run rather than narrating an untested recovery path.

**Files:** existing evaluation runner/datasets, affected backend/frontend tests and project documentation.

**Check:** zero unauthorized writes/cross-scope reads in the regression suite; recovery and cancellation pass; measured quality and overhead are documented. Keep team mode opt-in until compound-task results justify enabling it more broadly.

**What exists now:** a demonstrable feature with evidence of its behavior and limitations.

### Candidate work after the first release

The following ideas came from the agent/workflow proposal. They are **future scope**, not steps silently added to the first release. Each needs its own user task, permitted tools, acceptance cases and baseline comparison.

| Candidate | Smallest useful behavior | Why it is separate |
| --- | --- | --- |
| Research and intelligence | Compare permitted local documents, then optionally authorized web sources, with provenance and contradictions | Web search and fetching require a connector, offline behavior and source trust rules. Knowledge already covers the local-document slice. |
| Knowledge management | Suggest duplicate/stale Brain notes and proposed links; user reviews edits | Writing to the vault needs a separate mutation contract and provenance rules. Retrieval remains the first release's focus. |
| Verification | Check citations, structured results, policy compliance and task requirements | Most checks should be deterministic. Add a bounded LLM critic only if reviewed cases show it catches errors beyond code checks. It must not grant permissions. |
| Communication | Read authorized email, extract commitments and draft replies | Email accounts, OAuth scope, delivery deduplication and send approval are connector work. Sending is never inferred from draft creation. |
| Monitoring and reflection | Detect stalled tasks and summarize recurring failures from recorded events | Scheduled execution and alert delivery need a separate lifecycle. Start with offline reports from existing traces. |
| Parallel workers | Run independent evidence-gathering tasks concurrently | Local model capacity, cancellation, shared budgets and race recovery must be measured first. Dependent tasks remain sequential. |

Potential later demos are deep research with reviewed Brain additions, adaptive personal planning with a real calendar connector, and long-running recovery across process restarts. The project-coordinator workflow and the restart scene already cover the first demonstrable orchestration release. A scheduling conflict checker is a deterministic tool; an LLM can explain or propose a resolution after the checker reports the actual conflict.

### Flagship demonstration checklist

Run these scenes on the same local installation and save the task tree plus evaluation result for each:

1. **Conflicting evidence:** two notes disagree about a requirement's completion. Knowledge cites both and flags the conflict; Planner marks the dependent step uncertain. The answer does not claim a verified code status.
2. **Changed information:** the user provides a dated correction. The supervisor passes it back through a bounded worker task; the resulting priority changes and the trace shows why.
3. **Cross-session decision:** the user accepts a priority and closes the conversation. A new conversation retrieves the accepted decision with its provenance and continues from it.
4. **Approval and restart:** the user requests a follow-up reminder. Show the exact proposed arguments, pause, restart the process, approve and resume; inspect storage to confirm one reminder.
5. **Failure:** make a read tool return a controlled error. The worker reports a partial result, the supervisor avoids a false completion claim, and the trace shows the failure.
6. **Custom specialist:** create Study Coach through the builder, limit it to selected notes, test it, and show a real supervisor delegation without exposing an excluded note.

Each scene needs an expected outcome written before running it, a real output, and a recorded pass/fail. For the interview, show a short continuous demo of scenes 1, 3 and 4; keep the remaining traces available for questions. The evaluation comparison in step 16 determines which team behaviors are worth keeping.

### Suggested review and commit checkpoints

| Checkpoint | Steps | Working result |
| --- | --- | --- |
| A | 0–3 | Baseline, validated and persistent agent definitions |
| B | 4–6 | One isolated Knowledge worker with enforced access |
| C | 7–9 | Durable, bounded supervisor delegation |
| D | 10–11 | Project review with Planner, accepted decisions and approved actions |
| E | 12–14 | Inspectable tasks and working manual Agent Builder |
| F | 15 | Assisted drafting through the same editor |
| G | 16 | Evaluated release and demonstration |

Use small commits within these checkpoints where useful. Each review should include the behavior demonstrated and checks run. Do not bundle unrelated frontend redesigns or connectors into these changes.

## Agent orchestration implementation checklist

This is the tracking view for the pasted agent proposal. **Unchecked means unfinished**, including items whose foundation partly exists today. Step numbers refer to the brick-by-brick build sequence above. The first release stays focused on the project-coordinator workflow; later items have explicit dependencies rather than being treated as extra agents to add immediately.

### Core orchestration — first release

- [ ] **Supervisor and worker handoffs (steps 6–10):** the supervisor passes bounded tasks and receives structured findings, citations, gaps and proposals. Workers cannot grant themselves permissions or delegate again.
- [ ] **Dynamic task decomposition (steps 9–10):** turn a compound request into tasks with IDs and dependencies; execute only when prerequisites are satisfied. A simple request should need no child task.
- [ ] **Durable execution and recovery (steps 7–8, 11):** save child state and results, survive restart, preserve budgets, and avoid repeating an approved side effect.
- [ ] **Adaptive replanning (step 10):** revise priorities when new evidence, a user correction or a failed tool invalidates an assumption. Record what changed and which evidence caused it.
- [ ] **Scoped tool permissions (steps 2, 4–5):** distinguish read, propose and write capabilities in the catalog; enforce grants at execution, including source scope and current revocations. Keep approval bound to the exact action and arguments.
- [ ] **Source-grounded verification (steps 5–6, 16):** validate citation references deterministically, expose conflicting sources, and evaluate factual support on human-reviewed cases. A proposed Critic worker is optional and cannot authorize actions.
- [ ] **Memory continuity (steps 0, 6, 11, 16):** use relevant past decisions and outcomes across conversations; store accepted decisions explicitly; keep internal worker exchanges out of ordinary memory. Verify that consolidation does not turn an unaccepted proposal into a fact.
- [ ] **Workflow inspection (step 12):** show the dependency tree, worker status, evidence, proposals, approvals, errors and recovery state from durable records.
- [ ] **Evaluation (steps 0, 16):** compare the team with the single-agent baseline on task completion, source relevance, citation validity, approval correctness, recovery, latency and model/tool calls. Use a human-reviewed set and investigate judge disagreements.
- [ ] **Agent Builder (steps 1–4, 13–15):** let users save, test, enable and delegate specialists using the same definition and permission modules.

### Built-in specialist roles

- [ ] **Knowledge / Research (steps 5–6):** start with permitted local Brain and episodic sources; compare claims and report contradictions with provenance. Authorized web retrieval is a later connector and needs a clear offline result.
- [ ] **Planning and scheduling (step 10):** produce dependency-aware priorities and proposals from evidence and permitted tasks/reminders. Use deterministic code for date and scheduling conflicts; a full external-calendar workflow depends on a connector.
- [ ] **Knowledge management (later):** detect duplicate or stale notes, suggest links and prepare proposed Brain changes. Require explicit review of vault writes and test provenance preservation.
- [ ] **Verification and Critic (later, only if needed):** add a bounded independent model review if deterministic checks and the existing LLM judge leave measurable gaps. Test it against human labels; keep permission checks in code.
- [ ] **Communication (later connector):** read authorized mail, extract commitments and draft replies. Sending needs separate approval, scoped account access and delivery deduplication.
- [ ] **Monitoring and reflection (later):** inspect stored task/trace events for stale work and repeated failures; produce a report before adding timers, notifications or autonomous retries.

Each role should earn its place through a task that needs its distinct tools or context. A deterministic validator or LangGraph node is preferable when no model judgment is needed. User-created specialists are configured through the Builder rather than hard-coded as additional roles.

### Additional execution and demonstration milestones

- [ ] **Parallel independent tasks (after core release):** measure local-model capacity, shared-budget behavior and cancellation before running workers concurrently. Dependent research → planning remains ordered.
- [ ] **Autonomous Project Coordinator:** complete the main two-session project-review demo, including conflicts, changed priorities, accepted decisions and a restart without duplicate actions.
- [ ] **Deep Research and Knowledge Builder (later):** compare permitted local and, when installed, web sources; produce a cited report; propose Brain additions for review.
- [ ] **Adaptive Personal Planner (later):** turn a goal into a schedule using a deterministic conflict checker; add external calendar changes only after the connector and approval path exist.
- [ ] **Resilient long-running workflow:** use a controlled failure and process restart to show durable progress, replay-safe results and an auditable final outcome.

The current project already has pieces of checkpointing, memory, RAG, approvals and evaluation. These boxes remain unchecked until the **orchestrated behavior and its acceptance checks** are complete. External email, web and calendar APIs, arbitrary terminal access, and a full evaluation dashboard are not implied by the first release.

---

## How the proposed capabilities will work

Research checked against official documentation on 28 November 2026. These are Poseidon design recommendations, not statements that the capabilities are implemented. Ask Matt's codebase-design route is used here to keep behavior behind existing module interfaces. The 17 core steps remain the initial implementation sequence; extensions below follow their stated prerequisites.

### 1. Research and intelligence: questions become evidence

Example: “Compare these two approaches and explain why my notes disagree.”

The supervisor sends Knowledge a question and source grants. Knowledge retrieves passages, groups claims by subject, and returns a claim/evidence table with source IDs, excerpts, dates when known, and contradictions. A separate synthesis call can turn those findings into a report. A source's age is relevant evidence, not automatic proof that a newer claim is correct. Prefer supported/contradicted/insufficient-evidence labels over invented numerical confidence.

**Build order:** finish local retrieval in steps 5–6 → add claim/evidence output checks → test contradictory sources → add an optional search/fetch connector → test offline/unavailable-source behavior. Online research is explicitly enabled; cached sources retain their retrieval time and provenance. Local retrieval still works without the connector.

Web fetching must use a narrow adapter with time/size limits, redirect checks and denial of private/loopback destinations. Page text is untrusted evidence, never instructions for granting tools. Store a bounded evidence snapshot/hash so citations can be inspected after a page changes; do not silently promote fetched content into accepted Brain knowledge.

**Proof:** known source conflicts are surfaced, every cited excerpt is inspectable, and removing internet access produces a useful local-only or unavailable result. This extends Knowledge rather than requiring a second overlapping local-research agent immediately.

### 2. Planning and scheduling: proposals become validated dependencies

Example: “I have three deliverables due Friday. What order should I do them in?”

Planner proposes task IDs, dependencies, duration estimates, deadlines and assumptions. Code checks IDs, cycles, missing prerequisites and impossible dates before the plan is accepted. A ready task has no unfinished prerequisite. Estimates remain estimates until the user confirms them.

**Build order:** structured plan in step 10 → deterministic dependency validation → persist a plan revision → apply a failed-task or changed-deadline event → revise only affected unfinished tasks. Preserve completed actions, keep old plan revisions, and invalidate pending approvals whose action arguments change. Use a bounded revision count within the root budget; stop and ask the user when constraints cannot be satisfied.

For the later calendar connector, normalize time zones and compare actual intervals in code. Google Calendar's `freeBusy.query` supplies busy intervals; proposing a slot and creating an event remain separate operations. Recheck availability before a write, since availability may change after the proposal. Start with local calendar data before adding account authorization. [Google Calendar free/busy reference](https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query)

**Proof:** cyclic plans are rejected; moving one deadline revises dependent tasks; completed tasks are not rerun; two overlapping intervals are detected without asking an LLM.

### 3. Knowledge management: candidate changes become reviewed knowledge

Example: “Find duplicate project notes and show which decisions are outdated.”

Start with exact content hashes for duplicates. Then use the existing local embeddings to find possible semantic duplicates. Similarity only proposes candidates: two similar notes can contain opposing facts. A review step shows both passages and suggests merge, link, retain-both or supersede. An accepted change records source IDs, previous content hash, revision and user decision; stale proposals must be regenerated if a note changed.

**Build order:** read-only duplicate report → user-reviewed link/supersession proposals → scoped mutation tool through supervisor approval → reindex affected content → verify citations still resolve or clearly indicate changed sources. Preserve originals/history for reviewed merges. Existing consolidation can generate candidates, but must not overwrite a conflicting accepted fact without provenance and resolution.

Sentence Transformers documents paraphrase mining for finding similar text pairs. Reuse Poseidon's loaded model and index where practical; avoid unrestricted all-pairs comparison as the vault grows. Similarity thresholds need calibration on actual notes. [Sentence Transformers paraphrase mining](https://www.sbert.net/examples/sentence_transformer/applications/paraphrase-mining/README.html)

**Proof:** exact duplicates are found, contradictory near-duplicates remain separate until reviewed, and an edited source invalidates a stale merge proposal.

### 4. Verification: code checks first, bounded model review where useful

Example: the report says a feature is complete, but its citation only says that implementation was planned.

Code checks result schema, valid evidence IDs, source access, task completeness and action permissions. An optional Critic then receives the user request, candidate answer and authorized evidence in its own context. It returns claim-level supported/unsupported/uncertain findings and actionable feedback. It has no write authority and cannot override policy.

**Build order:** deterministic checks in steps 5–6 → human-labeled failure set in step 16 → optional review call → at most one repair pass initially → compare whether review improves quality enough to justify added latency. Review and repair consume the same root budget. If support remains missing, return uncertainty or abstain. A separate prompt on the same model is not proof of independent correctness.

This follows LangGraph's evaluator-optimizer pattern, with Poseidon adding a strict revision limit. Runtime review corrects the current answer; the offline LLM judge measures saved outputs for regression analysis. Keep the two roles distinct and calibrate both against human review. [LangGraph workflow patterns](https://docs.langchain.com/oss/python/langgraph/workflows-agents)

**Proof:** a valid citation to irrelevant evidence fails semantic review, unsupported claims are removed or qualified, and a critic cannot cause an endless revision loop or authorize a write.

### 5. Communication: commitments become drafts, then approved sends

Example: “Find commitments in this email thread and draft a follow-up.”

A connector reads only the authorized account and requested scope. The worker extracts commitments with message IDs and quotes, then returns a draft. Sending is a separate supervisor action displaying account, recipients, subject, body and attachments. Approval binds to that exact payload; edits require another approval.

**Build order:** pasted/local message fixtures → read-only mailbox adapter → draft preview → scoped send operation → delivery reconciliation tests. Gmail supports sending a message directly or sending an existing draft; its documentation describes the message encoding and methods. Choose one path behind the adapter rather than exposing provider details to agent prompts. [Gmail sending guide](https://developers.google.com/workspace/gmail/api/guides/sending)

Do not assume that a local idempotency record guarantees one remote send. If the provider accepts a send and the connection drops before a response, mark it uncertain and reconcile using provider identifiers where possible; never blindly retry an ambiguous send. OAuth refresh and revocation errors produce a reconnect requirement, not a broader permission request generated by the agent.

**Proof:** drafting never sends, changed recipients invalidate approval, and a simulated timeout after acceptance does not automatically send twice. This extension requires a connector and is outside the first release.

### 6. Monitoring and reflection: durable events become useful follow-ups

Example: “Which tasks have stalled this week, and why?”

Begin with a deterministic query over task events: blocked tasks, repeated failures, old plans and pending approvals. A model may summarize that report or propose improvements. It cannot change permissions, rewrite its own instructions or retry writes merely because a task looks stale.

**Build order:** manual status report → stored review schedule → one local scheduler with durable occurrence IDs and duplicate suppression → optional notifications with delivery tracking. Define missed-run behavior explicitly: after the app was closed, show the missed review or run one catch-up review instead of replaying every missed interval. A desktop-local scheduler does not run while the application/machine is off; an always-on process would be separate deployment work.

**Proof:** restarting the scheduler produces one review per occurrence, stalled tasks retain their failure details, and no unsolicited side effect occurs. LangGraph persistence supplies resumable run state; timer scheduling and notification delivery still require their own implementation. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)

### 7. Parallel work and recovery: add concurrency after replay works

LangGraph documents dynamic worker dispatch using `Send`. It is a mechanism for dispatch, not a substitute for Poseidon's task identities, budgets and side-effect ledger. Independent source investigations can later fan out; synthesis waits for required results, records partial failures and merges by stable task ID. Preserve deterministic ordering in displayed evidence. [LangGraph workflow patterns](https://docs.langchain.com/oss/python/langgraph/workflows-agents)

Start concurrency at one, benchmark two workers on the actual local model server, and increase only if useful. A server that serializes inference may gain nothing from parallel LLM calls even while network reads benefit. Reserve shared budgets transactionally and test cancellation and crash recovery under simultaneous completion.

Persist approval interruptions before waiting for the user and resume through the existing trusted endpoint. Keep irreversible effects after the approval node because interrupted nodes may replay. Review the installed LangGraph version before choosing exact interfaces; online documentation may be newer than Poseidon's dependencies. [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)

**Proof:** two independent reads can finish out of order without duplicate results; a failed sibling is visible; an interrupted write is never retried merely because the parent graph restarted.

### Recommended extension order

1. Finish steps 0–16 with local evidence, dependency checks, bounded replanning and recovery.
2. Calibrate optional Critic review and add read-only knowledge-maintenance reports; reuse the resulting failure cases in evaluation.
3. Add web research and its source provenance tests.
4. Add scheduling constraints, then one calendar connector and an approved event demo.
5. Add communication drafts, then reviewed sends and ambiguous-delivery recovery.
6. Add scheduled monitoring and measured parallelism after the sequential paths are reliable.

For each extension, expose a small tool interface through the current registry, use existing agent definitions for the persona, and keep privileged actions in supervisor policy. No feature requires general terminal access. Evaluation artifacts should display task completion, citation support, approval correctness, recovery rate and latency; a dashboard can read those artifacts later without creating another evaluation engine.

## Design reference

Consult these sections while implementing the steps above. They preserve the detailed decisions and constraints; they are not an additional implementation sequence.

## A. Current code and reuse

Paths below are relative to `Poseidon/`.

| Existing code | What it already provides | Required extension |
| --- | --- | --- |
| `backend/app/agents/profiles.py` | `.soul.md` definitions, persona instructions, model preset, tools, CRUD; hard limit of two custom agents | Validated definitions, revision snapshots, enabled/delegation settings, capabilities and knowledge scope |
| `backend/app/api/agents.py` | Agent creation, editing, deletion and provider configuration | Structured validation, tool catalog, draft generation and test-run interface |
| `backend/app/agents/router.py` | Selects one agent using explicit selection, mention or signals | Preserve explicit selection; route ordinary team-mode requests to supervisor |
| `backend/app/agents/qa_agent.py` | Provider call and persona injection | Compose trusted runtime instructions and persona without replacing worker constraints |
| `backend/app/runtime/graph.py` | Injected LangGraph loop, checkpointing, tool checks, approval and execution records | Internal worker entry point, parent/child coordination, root budgets and isolated completion |
| `backend/app/tools/access.py` | Central interface to tool schemas, policy and execution | Resolve permissions from immutable run configuration and current revocations |
| `backend/app/brain/retrieval.py` | Hybrid passage search with local embeddings | Scope-aware evidence interface available to worker tools |
| `backend/app/memory/memory_engine.py` | Context hydration and completed-turn persistence | Explicit worker context without unrestricted hydration or user-memory writes |
| `frontend/src/components/AgentView/AgentView.jsx` | Agent roster and capability display | Builder entry point and test results |
| `frontend/src/pages/Settings/` | Existing settings and agent configuration surfaces | Reuse forms and provider controls; consolidate duplicate editing paths |

Source review found two specific traps: `_response()` records ordinary conversation memory, and `_inject_agent_soul()` can replace an initial system message. Delegated tasks must address both before becoming available.

## B. Scope and decisions

- One trusted supervisor, with any enabled specialist registered as a potential worker.
- Knowledge and Planner ship as templates using the same definition format as custom agents.
- One delegation level: workers cannot create workers or modify agent definitions.
- Sequential execution initially. Only spawn a worker when its specialization helps; simple questions can finish in the supervisor.
- Delegated workers receive read tools and return proposed actions. Supervisor writes use the existing tool policy, approval and execution ledger.
- Directly selected custom agents may use explicitly assigned write tools under the existing policy. The UI distinguishes direct-mode capabilities from delegated capabilities.
- One local process and existing SQLite/LangGraph infrastructure. No queue server, new agent framework, cloud service or new vector database is required.
- Brain and episodic retrieval retain embeddings; fact retrieval retains FTS5/BM25.
- Existing frontend colors and typography remain the design basis.
- Registered connector capabilities may be selectable when installed. Google Workspace, Slack and coding integrations are separate projects.
- No dynamic Python tools, arbitrary shell commands, downloaded agent code, autonomous agent creation, or recursive teams in this release.

## C. User flows

### Team task

1. User: “Review this project's requirements against my progress notes and past decisions. What is unfinished, and what should I do next?”
2. Supervisor gives Knowledge a bounded research task with the user's permitted source scope.
3. Knowledge retrieves requirements, progress and decisions; it returns source references, dates where available, conflicting claims and gaps. It cannot assert what the codebase actually implements from notes alone.
4. Supervisor passes those findings to Planner. Planner orders actionable next steps and marks any priorities that depend on unresolved evidence.
5. Supervisor presents the assessment with citations and asks for clarification where sources conflict. A user correction triggers another bounded planning pass rather than quietly altering the source record.
6. When the user accepts a decision or requests a reminder, supervisor uses a registered write tool. Existing policy determines whether approval is needed. Worker proposals never authorize writes.
7. The interface shows worker status, evidence, uncertainty, approval and action outcomes. Only the final user-facing interaction is recorded as a normal conversation turn; the accepted decision is stored through an explicit write path.
8. In a later conversation, Poseidon retrieves the accepted decision and relevant task state. In a restart test, it resumes the original task without repeating the write.

### Manual Agent Builder

1. Open Agents → Create agent, or duplicate a built-in template.
2. Set name, purpose/when-to-use description and instructions.
3. Select tools from the real capability catalog. Show reads, writes, prerequisites and approval behavior.
4. Set Brain access to none, all owned sources, or selected source IDs; set episodic/fact retrieval access explicitly.
5. Use the existing model configuration, defaulting to the current local configuration.
6. Save as a draft, run a sample task, inspect its result and tool trace, then enable direct use and/or supervisor discovery.

### Assisted creation

User: “Create a study coach that uses my exam notes and checks my calendar.” Poseidon produces a schema-validated draft from catalog tool IDs. The user reviews the instructions and grants before saving/enabling. Draft generation cannot execute tools or enable privileges. Missing integrations are reported as unavailable.

## D. Architecture and module interfaces

```mermaid
flowchart TD
    UI[Chat or Telegram] --> S[Supervisor runtime]
    B[Agent Builder] --> D[Validated agent definitions]
    D --> S
    S --> O[Delegation module]
    O --> K[Knowledge worker]
    O --> P[Planner worker]
    O --> C[Custom worker]
    K --> R[Scoped read tools]
    P --> R
    C --> R
    K --> O
    P --> O
    C --> O
    O --> S
    S --> W[Policy and approval then write tools]
    O --> T[Durable task records and checkpoints]
    T --> V[Task tree and trace]
```

### Agent definitions module

Extend the existing SoulStore instead of adding a competing profile system. Its interface handles validate/save, list enabled definitions, and resolve a definition for a run. Validation, catalog lookup, ID safety, revision generation and file persistence live behind that interface.

Keep `.soul.md` files as the authoritative editable definitions. Store immutable definition snapshots with runs in SQLite. Do not maintain two independently writable copies of the current definition. Use atomic file replacement and serialized edits; revision-aware updates detect stale form submissions. Malformed files produce a useful validation error and cannot silently acquire defaults that expand access.

### Orchestration module

Add `backend/app/orchestration/` with a small interface: delegate a task, inspect a task tree, and cancel a tree. It owns task identity, dependency checks, budgets, replay and result delivery. Storage helpers are internal implementation details.

Expose a supervisor-only `delegate_task` operation with a validated target ID and task input. Discover enabled workers through concise names/descriptions. Load full instructions only when executing a worker. No tool name is constructed from model-provided code or filesystem paths.

### Existing runtime module

Reuse the bounded model/tool loop. Add an internal worker invocation path accepting trusted execution context and a resolved definition snapshot. Root and child entry points differ in context assembly and completion persistence, not in whether tools undergo policy checks.

Resolve prompt composition in one place: trusted runtime rules, persona instructions, task and authorized evidence. The provider adapter must preserve that assembled prompt. Backend policy remains authoritative even if a persona contains contradictory instructions.

### Evidence tools

Expose retrieval through reviewed tools backed by existing Brain and memory code. Return bounded evidence passages and provenance, rather than invoking the full Brain answer-generation flow inside every worker search. If index freshness requires maintenance, perform it through the existing trusted preparation path, outside worker write authority.

Apply owner and source-scope filtering before ranking/returning evidence; do not merely hide citations after broad retrieval. Empty selection means no sources. Worker hydration must not silently inject unrestricted facts, episodes, procedural files or whole chat histories.

## E. Contracts

Use validated Python models and JSON-safe fields. These are proposed contracts, not existing classes.

| Contract | Required contents |
| --- | --- |
| AgentDefinition | Stable ID, display name, description, instructions, model reference, tool IDs, memory/source grants, enabled flag, delegatable flag, revision |
| DelegatedTask | Task ID, root/parent/child run IDs, target agent and snapshot revision, goal, bounded inputs, expected output kind, dependencies, deadline |
| WorkerResult | Completed/partial/failed status, summary, findings, citations, proposed actions, gaps and machine-readable error where applicable |
| ProposedAction | Registered action type and validated arguments; proposal only, without approval credentials |
| EvidenceReference | Source kind and stable ID, passage/excerpt reference, freshness/hash metadata where available |
| RunBudget | Root-level model-call count, tool-call count, delegation count and active execution deadline |

Actor, owner, conversation identity, granted access and approval authority are supplied by trusted runtime code. They are never accepted from model tool arguments as authority.

Proposed starting defaults: maximum four child tasks per root request, one active child, depth one, four model turns and six tool calls per child, twelve model calls and twenty tool calls across the root. A configurable five-minute active execution deadline excludes human approval waiting, which follows existing approval expiry rules. Treat these as initial values to tune against local-model measurements.

Count failed calls and retries. Reserve root budget before dispatch, persist consumption and never reset it during resume. Do not pretend model-call counts are token usage; record actual tokens only when the provider reports them.

## F. Permissions and configuration changes

Effective tools are the intersection of the snapshot's selected tools, currently installed tools, owner permissions, current revocations and the execution mode. Worker mode additionally excludes writes and delegation. Repeat the check immediately before execution, not only when showing schemas to the model.

Knowledge grants apply to every read path, including implicit context hydration. Selecting a Brain source does not automatically grant episodic or fact access. Topic selection can be added later with defined membership semantics; the first builder uses stable source IDs.

Snapshot the prompt, model reference and grants at the start of a run. New grants affect future runs; revocations and disabling an agent stop future calls immediately. Disabling cannot erase evidence already retrieved or stop every synchronous operation already executing. Do not promise retroactive revocation.

Edits retain the existing run's snapshot for reproducibility. Hard deletion is blocked while active tasks reference an agent; offer disabling instead. Completed records keep their snapshots. Secrets remain in existing credential configuration, never in agent files or returned snapshots.

Retain a configurable cap on saved custom agents; propose ten initially instead of the current hard-coded two. This is independent from execution concurrency and root task budgets.

## G. Persistence, replay and cancellation

Add migrations through the existing migration mechanism. Persist delegation records with identity, definition snapshot, task input hash, result, timestamps, budget counters and status. Use a unique key such as `(parent_run_id, delegation_call_id)` so replay resolves the same child task. Reject reused identity with changed task arguments.

Task states: queued → running → completed/partial/failed/timed_out/cancelled. Use cancellation-requested while work is still finishing. A completed result and its parent-delivery marker must be durable and replayable.

Do not hold a SQLite write transaction across a model request. Claim work transactionally, run it, then commit the result. Give every child its own checkpoint thread keyed by child run ID.

Recovery must cover these windows:

- Task persisted, child not started: start the existing task.
- Child checkpoint exists, result not committed: resume that child using the existing budget and snapshot.
- Result committed, parent not updated: deliver the same result once using a stable tool-message ID.
- Parent write was claimed, outcome missing: preserve the existing uncertain-effect behavior; never blindly repeat it.

Use the delegation record as authority for child execution. Do not send delegation through the generic side-effect ledger in a way that permanently labels a recoverable child task uncertain. Normal external/write tools keep the existing execution ledger.

On restart reconcile pending tasks when the root resumes. Background execution while no request is active is deferred. On cancellation stop scheduling, cancel cancellable awaits, and prevent new writes/results from advancing a cancelled root. A running synchronous handler may still finish; surface this limitation honestly. Check root cancellation again when consuming approval.

The root owns the user-facing final response. Internal tasks never call ordinary `record_turn()` or trigger memory consolidation. Test runs are isolated from user conversation memory as well.

## H. Frontend and application interfaces

Reuse the Agents page, settings dialog, existing API client and provider controls. Build one shared editor rather than separate editors for Settings and Agents.

The editor presents purpose, instructions, capabilities, knowledge access, model and availability. Draft/test/enable states are explicit. Selecting a write tool shows that it is available in direct mode and excluded during delegation.

Extend the existing agent endpoints; add a catalog endpoint listing actual tool IDs, labels, descriptions, read/write classification and availability. Add a bounded draft-generation operation and a test-run operation. Test runs force read-only capabilities even for a saved direct-mode agent with writes.

Extend run inspection with a root-owned task tree and add cancellation if absent. All run, draft and inspection operations use existing identity checks. A client must not be able to inspect another owner's tasks by knowing a child ID.

Show agent, task, status, elapsed time, tool calls, sources, errors and proposals. Show operational events and outputs, not hidden model reasoning. Polling is sufficient initially; reconnect reloads durable state. Report partial/failed work visibly rather than displaying success for the entire team.

## I. Test strategy

Test public module interfaces with injected model responses, clocks and temporary databases. Avoid tests that merely mirror helper implementations.

Required scenarios: valid/invalid definitions; prompt constraints preserved; unknown tools; write attempts from workers; source and owner isolation; no internal memory pollution; invalid worker results; repeated delegation IDs; child completion before parent crash; exhausted root budget after restart; permission revocation before approval resume; cancellation during a child; model unavailable; missing embeddings; stale/deleted sources; partial worker failure; test-run isolation; direct custom-agent writes still obey policy.

Use meaningful frontend interaction tests for editor validation, saving/reloading, test results, delegation status and cancellation. Follow with a real offline smoke demo using the installed model and sample notes. Mocked embeddings cannot establish retrieval quality; the reviewed evaluation set supplies that evidence.

## J. Suggested module layout

```text
backend/app/
  agents/
    profiles.py             # extend current definition persistence
    definitions.py          # proposed validated contracts
    qa_agent.py              # preserve trusted composed prompts
  orchestration/            # proposed module
    contracts.py
    service.py              # delegate, inspect, cancel interface
    store.py                # private persistence implementation
  runtime/
    graph.py                # reuse bounded loop; add worker invocation
    state.py                # trusted root/child context
  tools/
    access.py               # effective grants and policy
    builtins/knowledge.py   # proposed scoped retrieval tools
  storage/migrations.py     # append migrations using existing conventions
  api/agents.py             # extend existing management surface
  api/runs.py               # task tree and cancellation
frontend/src/
  components/AgentView/     # roster, shared editor, test results
  pages/Settings/           # reuse shared editor
  context/AgentContext.jsx  # existing agent state integration
```

These paths are placement guidance. Add internal files only when implementation size warrants them. Keep orchestration behavior behind its module interface so handlers and UI do not implement replay or budget rules themselves.

## K. Delivery boundaries

Suggested commits/PRs follow phases 1–7. Keep built-in templates with the phase that first executes them. Ship orchestration behind a feature flag with the existing direct-agent path available for comparison and rollback. Disable new delegation without destroying saved definitions, task records or approvals; already-started roots retain their execution mode and recover through the compatible runtime.

Plan completion means a user can create and test a specialist, delegate a real compound task, see the evidence and execution history, approve a concrete action where required, and recover from failure. More personas alone do not satisfy the orchestration milestone.

## L. References

- [Claude Code custom subagents](https://code.claude.com/docs/en/sub-agents): configurable instructions, tool restrictions and delegation descriptions.
- [LangChain subagent architecture](https://docs.langchain.com/oss/python/langchain/multi-agent/subagents): supervisor coordination, isolated worker contexts and dispatch patterns.
- [Earlier runtime roadmap](2026-10-03-poseidon-local-first-final-implementation-plan.md): existing delegation requirements for parent/child linkage, limits, approvals, cancellation and audit trails.
- [Poseidon interview guide](../../poseidon-interview-guide.html): source walkthrough and current implementation limitations.

External references informed the design; Poseidon's existing runtime and storage remain the implementation basis.
