# Poseidon LangGraph and agent review

Reviewed the local working tree on 2026-12-10, including uncommitted code. This is a review and a set of proposed acceptance checks. Implementation requires a separate decision.

## Decision

Retain the explicit LangGraph state machine. Poseidon needs to stop between a model decision and a tool effect, resume from a saved point, and apply the operator's current permissions. Those transitions are visible in the graph and have restart tests. A generic agent loop would still need Poseidon's approval store, task leases and execution journal. The highest-value changes concern how those pieces agree when a run stops or replays. [Graph](../backend/app/runtime/graph.py) · [Restart and approval tests](../backend/tests/test_durable_runtime.py)

1. **P1 · Observed at runtime.** A terminal graph can retain a pending tool call. Operator pause can also turn an internal tool result into a saved chat reply. Fix the terminal transition first. [Graph and reply construction](../backend/app/runtime/graph.py)
2. **P1 · Confirmed in code.** A supervisor commits a tool-budget charge before it creates the child task. Replay protects the child ID, but a restart between those operations can charge the same logical delegation twice. [Supervisor](../backend/app/orchestration/supervisor.py) · [Task store](../backend/app/orchestration/store.py)
3. **P1 · Confirmed check coverage, inferred disclosure risk.** Citation freshness is checked for saved worker findings, but the check is only as complete as the citations returned by the model. A custom worker's free-text summary can reach the supervisor with no citations. Decide the guarantee for derived text before expanding the sources agents can read. [Worker validation](../backend/app/orchestration/worker.py) · [Delivery](../backend/app/orchestration/service.py) · [Team result API](../backend/app/api/runs.py)

## What it means to create and run an agent

A saved agent is a validated profile with a revision, instructions, model selection and grants. Creation writes a profile file. Running it instantiates execution state with an agent ID and scope. FastAPI owns the long-lived runtime and SQLite checkpointer. A delegated worker gets its own task, budget and checkpoint ID while executing inside the same Python process. Its isolation relies on host-enforced context and tool restrictions. [Profile store](../backend/app/agents/profiles.py) · [Application lifespan](../backend/app/main.py) · [Execution scope](../backend/app/runtime/state.py) · [Task claim and checkpoint ID](../backend/app/orchestration/store.py)

| Entry path | Context visible to model | Authority at execution | Lifetime |
| --- | --- | --- | --- |
| Direct chat | Hydrated conversation and selected persona | Initial tool list intersected with current grants. Policy can deny, allow or request approval. | Graph thread keyed by run ID. Final reply recorded under the conversation key. |
| Unsaved preview | Draft instructions and test question | Draft tools filtered by registry read-only classification. Retrieval uses draft grants and caller identity. | Fresh in-memory saver, four model calls, six tool calls, 30 seconds. |
| Team supervisor | Hydrated conversation and delegation instructions | Model sees a synthetic delegation tool when eligible workers exist. Host validates target, sources and dependencies. | Durable root, persisted deadline and counters, process-local scheduling. |
| Knowledge or custom worker | Task goal and worker instructions | Knowledge is limited to Brain search. Custom workers can use granted read-only tools. Tool calls recheck authority. | Dedicated child checkpoint. Team runner bounds execution by 75 seconds and the remaining root deadline. |
| Planner | Goal and delivered Knowledge findings and citation references | Empty tool list. Validated proposed actions go to a separate owner-approval path. | Same child lifecycle with a same-root dependency check. |

Evidence for these boundaries is in [graph initialization and dispatch](../backend/app/runtime/graph.py), [preview](../backend/app/orchestration/preview.py), [supervisor](../backend/app/orchestration/supervisor.py), [worker scope](../backend/app/orchestration/worker.py), [team service](../backend/app/orchestration/service.py), [tool access](../backend/app/tools/access.py) and [approval settlement](../backend/app/orchestration/actions.py).

```mermaid
sequenceDiagram
    participant U as Client
    participant H as Team API and runner
    participant G as Shared LangGraph runtime
    participant D as Task and approval database
    participant C as Graph checkpoint store
    U->>H: Submit goal and request ID
    H->>D: Admit root
    H-->>U: Return run ID
    H->>G: Start or resume supervisor thread
    G->>H: Delegate with tool call ID and target
    H->>D: Reserve budget, queue and claim child
    H->>G: Run child under separate checkpoint ID
    G->>C: Save worker graph state
    G-->>H: Return worker output
    H->>D: Validate and settle child result
    H-->>G: Deliver correlated tool result
    G->>C: Save supervisor state
    H->>D: Settle root or park proposed actions
    U->>H: Poll result or resolve approval
    H->>D: Commit approved local effect and receipt together
```

The diagram follows a successfully admitted team request. The HTTP response and background scheduling can overlap. Model and tool calls are awaited within the run. A checkpoint can restore a graph position, while a separate application transaction determines whether a child, budget charge or effect already exists. LangGraph re-enters an interrupted node on resume. Poseidon's direct approval node therefore parks an idempotent request before the interrupt and dispatches the effect in the following node. [Team routes](../backend/app/api/runs.py) · [Direct approval and execution journal](../backend/app/runtime/approval_store.py) · [LangGraph replay semantics](https://docs.langchain.com/oss/python/langgraph/interrupts#side-effects-called-before-interrupt-must-be-idempotent)

## Findings and proposed acceptance checks

### 1. Close the tool batch consistently on terminal stops · P1

**Observed at runtime.** Using the real graph, a scripted model requested two reads. On a first-call executor timeout, the final checkpoint had no next node, one pending call, one tool reply and one executor invocation. With the operator pause active at dispatch, the checkpoint again had one pending call and one tool reply. The executor ran zero times and the returned reply exactly matched the final tool message. In both cases stopping further dispatch was correct. The missing result matters to checkpoint inspection and any consumer expecting a complete tool transcript. The pause case also affects the user because `_response` records the last message content as the assistant turn. [Graph functions `_finish_call`, `after_tool` and `_response`](../backend/app/runtime/graph.py)

**Proposed fix, small.** Reuse the graph's existing tool-limit convention. Preserve the first call's actual outcome, give each remaining ID a skipped result, empty the queue, and end on a human-readable assistant message. A skipped call must produce no execution claim or budget charge. Changing only reply formatting would leave the checkpoint inconsistent. **Gate:** run a two-call timeout and pause through `run_agent`, reopen each checkpoint, and assert complete correlation, zero pending calls, stable replay and the expected executor count. [Existing single-call timeout and multi-call success tests](../backend/tests/test_durable_runtime.py)

### 2. Charge a logical delegation once across replay · P1

**Confirmed in code.** `TeamRunner._delegate` checks for a prior child and calls `reserve_root` before `TeamService.queue`. The store uses separate write transactions. If the process exits after the reservation commits and before the child insert, recovery sees no child and can reserve again. No duplicated child or real outage was observed. A design that deliberately charges failed admission attempts is possible, but it needs an attempt identity and an explicit budget contract. [Delegation](../backend/app/orchestration/supervisor.py) · [Reservation, admission and existing-child lookup](../backend/app/orchestration/store.py)

**Proposed fix, medium.** Decide whether the counter measures accepted delegations. If so, reserve and insert in one store transaction after checking the call ID and input digest. Keep direct service callers' accounting explicit. **Gate:** simulate interruption at admission with disposable SQLite, reopen, replay the same logical call and verify one committed charge and one child. Conflicting input must still fail. [Existing recovery tests](../backend/tests/test_team_recovery.py)

### 3. Define revocation for text derived from retrieved evidence · P1

**Confirmed in code.** The host collects retrieved excerpt IDs. Worker validation verifies references selected in findings. A completed custom worker may return only a summary. Delivery checks saved citations, and the supervisor's freshness scan skips children without citations. Even a valid citation establishes provenance for that reference alone. **Inferred risk:** prose derived from another retrieved source could remain deliverable after that source changes or access is revoked. This review observed no disclosure. [Observed evidence and result validation](../backend/app/orchestration/worker.py) · [Saved delivery](../backend/app/orchestration/service.py) · [Root freshness scan](../backend/app/orchestration/supervisor.py)

**Proposed decision, medium.** For new team deliveries, bind evidence-bearing output to the host-observed source references that entered the worker context. Revalidate those references before redelivery. Workers that performed no retrieval can still give uncited advice. This conservative policy can withhold an answer when a retrieved but unused source changes. A more precise alternative would restrict deliverable text to individually supported findings. Specify behavior for old stored results lacking provenance before migration. **Gate:** with fictional evidence, confirm that changed evidence yields a partial result and no derived prose in new team deliveries, while advice without retrieval remains available. Existing conversation history has a separate retention contract. [Existing cited-result revocation coverage](../backend/tests/test_team_recovery.py)

### 4. Keep the team recovery loop alive · P1, existing hardening ticket 03

**Confirmed in code, failure impact inferred.** An exception in `unfinished()` or `schedule()` exits `_recover`. Logging errors from individual background jobs does not supervise the scanner itself. The API can remain reachable while recovery stops scheduling abandoned work. **Proposed fix, small:** isolate per-root errors, retry transient scan failures with bounded backoff and propagate shutdown cancellation. **Gate:** fail one scan, then prove a previously queued root settles once. Restarting the whole server is a manual fallback. [Recovery loop](../backend/app/orchestration/supervisor.py) · [Existing ticket](backend-hardening-plan.md)

### 5. Decide how much replay protection output repair needs · P2

**Confirmed in code, crash outcome inferred.** After the worker graph ends, invalid structured output triggers one tool-free repair model call. The repair consumes budget. Its successful output becomes durable at task settlement. A restart before settlement can revisit the original invalid checkpoint and spend budget again. **Proposed decision, medium:** either document bounded, repeatable repair and count each attempt, or persist the repair stage and its result when repeat cost matters. Even a checkpointed stage cannot guarantee a provider charges once after a lost response. **Gate:** recover from a completed graph with invalid output and a nearly exhausted budget. Assert the documented terminal status and the number of provider attempts. [Worker repair](../backend/app/orchestration/worker.py) · [Task settlement](../backend/app/orchestration/service.py) · [Existing repair test](../backend/tests/test_knowledge_worker.py)

### 6. Bound process-local run locks · P2

**Confirmed in code.** `HarnessRuntime.lock` adds an entry per direct run ID. The dictionary has no eviction and the HTTP chat endpoint generates a fresh ID per request. The entry count therefore grows during a long-running process. Heap or latency impact was not measured. **Proposed fix, small:** give locks a lifetime covering holders and waiters, or use a bounded set of striped locks if occasional unrelated requests may serialize. **Gate:** exercise many finished runs and concurrent waiters on the same ID. Verify bounded retention and mutual exclusion. [Lock ownership](../backend/app/runtime/graph.py) · [Run ID allocation](../backend/app/api/chat.py)

### 7. Align preview freshness and agent enable semantics · P2 decisions

* **Preview freshness, confirmed in code.** The return path rechecks Brain content but appends fact and episode citations without the corresponding existence or active-state check. Retrieval itself is scoped. Decide whether preview promises freshness at read time or return time. For the latter, reuse the current-evidence check and exercise a fact deactivated before return. Small change. [Preview](../backend/app/orchestration/preview.py) · [Existing evidence checks](../backend/app/tools/builtins/knowledge.py)
* **Enabled status, confirmed in code.** A model-generated draft is disabled, non-delegatable and unsaved. Manual creation defaults to enabled and validates the definition. The disabled-to-enabled update additionally checks provider availability. An enabled flag therefore does not establish current provider health. Prefer documenting eligibility and reporting health separately. If every activation must verify health, account for offline profile authoring and legacy create callers. Small contract decision. **Gate:** cover enabled create, draft enable and an already-enabled provider going offline. [Draft and profile routes](../backend/app/api/agents.py) · [Profile validation and save](../backend/app/agents/profiles.py) · [Legacy contract tests](../backend/tests/test_agent_definitions.py)

## Verification and sequencing

The focused run passed **56 tests in 22.36 seconds** across agent definitions, adapter, drafts, preview, durable runtime, Knowledge, team recovery, planning, approvals and API. Repeat from the repository root:

```powershell
$suites = 'agent_definitions','agents_adapter','agent_draft','agent_preview','durable_runtime','knowledge_worker','team_recovery','team_planning','team_approvals','team_api'
$paths = $suites | ForEach-Object { "backend/tests/test_$_.py" }
.\venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short @paths
```

The two terminal-batch observations came from an additional temporary fixture probe against `run_agent` and `graph.aget_state`, using an in-memory checkpointer, temporary SQLite, a scripted model and fake tool executor. The pause probe set the host guardrail state at dispatch. The probe was not committed as a regression. These checks establish deterministic runtime behavior. Live model reliability, quality, latency, crash frequency and production disclosures were not measured. The [P13 evaluation gate](state.md) remains open.

**Suggested implementation order after approval:** close terminal batches, make delegation accounting atomic, then implement scanner recovery using existing hardening ticket 03. Agree on the evidence-delivery guarantee before changing persistence. Follow with the smaller lifecycle and API contracts. Keep the four-layer memory design in place. Review tickets 01, 02 and 04 in the [existing hardening plan](backend-hardening-plan.md) as separate history and diagnostic-privacy work.

The audit used the installed Agents Best Practices, LangChain Architecture and LangChain Build Agent guidance, plus the framework's published interrupt semantics. Environment inspected: LangGraph 1.2.15, langchain-core 1.6.10 and langgraph-checkpoint-sqlite 3.1.2. The installed Agents Best Practices snapshot reported v1.18.0. Its upstream revision could not be verified.
