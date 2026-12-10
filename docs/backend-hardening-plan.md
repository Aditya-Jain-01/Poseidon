# Poseidon backend hardening plan

Status: proposed for interactive implementation. Goal: an operator can trust the history, privacy, permissions and replay behavior of a local Poseidon run, and a new contributor can find the code that owns each guarantee.

Use the [audit](engineering-audit.md) for evidence, the [architecture guide](architecture-guide.md) for call paths, and the [decision review](adr/backend-audit.md) for alternatives. A1 was reproduced. A2 and A3 describe credible failure paths. A4 confirms collection of ordinary chat prose; actual disclosure was not observed. A5 through A8 are performance, reproducibility, measurement and API-contract work.

## Delivery contract

Before starting the agent-runtime work, read the [LangGraph and agent review](langgraph-agent-review.md). It records the two-call terminal-state reproduction, delegation accounting and evidence-delivery decisions that affect ticket 05. Its acceptance checks are proposals pending approval.

Read [state.md](state.md) first, then [instructions.md](instructions.md), the audit, this plan and the files named in the ticket. Check the working tree before editing. Run tickets in numbered order. Ticket 01 has no blocker; each subsequent ticket follows acceptance of its predecessor. Only the final live exercise needs reviewed cases and a reachable model. Each ticket fits one backend or measurement change. Existing P13 remains independently tracked.

Working, episodic, semantic and procedural memory are a protected boundary. Preserve their storage, retrieval, consolidation, hydration and public behavior. The retrieval benchmark below targets the separate Brain document index. Distinguish diagnostic copies of content from intentional conversation and checkpoint persistence.

For each approved ticket, show the current behavior and trade-off, add a failing public-interface regression where behavior changes, implement the smallest fix, and record the exact verification result and remaining limits in the ledger. Use disposable SQLite, fictional records and scripted models for deterministic checks. In the commands below, TEST means the following PowerShell command from Poseidon followed by the listed test paths (prefix each filename with backend/tests/).

```powershell
.\venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --tb=short
```

## Tickets

### 01. Restore complete inspector history after restart (A1, P1)

Read runtime/trajectory.py and api/runs.py under backend/app. In a fresh test_trajectory.py use a migrated temporary DB. Record A, recreate the store, record B and read immediately. Make SQLite authoritative for persisted runs. Preserve the existing response shape and explicitly exercise the in-memory fallback. Prefer a database read over maintaining another cache invalidation protocol. Gate: TEST test_trajectory.py. Warm and cold readers return A and B once, in order.

### 02. Make concurrent trace writes durable and bounded (A2, P1)

In TrajectoryStore.record allocate the next index and insert inside one SQLite write transaction. Use an ordinary insert so collisions surface. Cover a pre-existing index gap. Avoid retaining every durable step twice for the life of the process. On persistence failure issue a bounded metadata-only diagnostic and define how callers distinguish incomplete telemetry. Gate: TEST test_trajectory.py test_team_api.py. Synchronize two independent writers against one DB; all distinct events survive reopening. Inject a write failure and verify the diagnostic carries no event body.

### 03. Keep the team recovery scan alive (A3, P1)

Read orchestration/supervisor.py, store.py and main.py. Inject one transient SQLite error at unfinished-root scanning. Retry recoverable errors with capped backoff, reset after success, and let task cancellation propagate during shutdown. Separate one bad root from scanner-wide failure. Expose degraded recovery through a sanitized health or log signal. Gate: TEST test_team_recovery.py test_team_api.py. Observe the queued root complete once after recovery, preserve live leases, and verify shutdown during backoff. Deployment assumption: one scheduler per instance. Multiple schedulers would require a durable root claim.

### 04. Minimize diagnostic data (A4, P1)

Trace chat, Telegram, audit, trajectory, provider errors and gateway serialization using fictional sentinel prose and fake tokens. Inventory which fields each surface needs. Prefer an allowlist of run ID, event kind, agent, outcome, timing and error class. Preserve approval arguments where required for the operator decision and keep diagnostic payloads separate. Document retention and historical exposure; any purge of existing records requires a separate owner decision. Add test_audit_privacy.py. Gate: TEST test_audit_privacy.py test_durable_runtime.py. Assert the sentinel is absent in new diagnostic rows, gateway output and captured logs for success and failure; the operator can still identify the failed operation. Verify with sentinel presence assertions rather than printing contents.

### 05. Make agent creation and LangGraph authority legible (design review)

Read api/agents.py, agents/profiles.py, runtime/graph.py, tools/access.py, orchestration/preview.py, worker.py and service.py. Trace draft generation, revision-checked save, enable, preview and delegate through dispatch. Write a small mode/authority table in the architecture guide. Characterize direct, preview, worker and supervisor behavior first. Where two paths enforce the same rule, move it behind the existing scope or tool-access interface. Preserve mode-specific differences, persisted scope keys and checkpoint compatibility. Use descriptive policy names and replace repeated permission branches only where the tests show equivalence.

Gate: TEST test_agent_definitions.py test_agents_adapter.py test_agent_preview.py test_team_api.py test_team_approvals.py test_durable_runtime.py. A generated draft has zero grants; stale revision fails; previews have no durable side effects; revocation between admission and dispatch is honored; an invented tool gets a denial result; cancellation or budget exhaustion stops further dispatch; replay produces one local approved effect. Use scripted calls to exercise the normal graph entry point. Keep an already-clear boundary when characterization reveals no useful extraction.

### 06. Give direct chat an explicit retry contract (A8, P2)

Read api/chat.py, api/runs.py, orchestration/store.py and storage/migrations.py. Proposed decision: optional client request ID. Preserve existing behavior when absent. Bind a key to trusted owner and canonical input including thread and agent. Use an atomic admission record before dispatch. Define completed, in-flight, interrupted and conflicting replay responses. Keep interrupted work identifiable after restart. Avoid re-executing an uncertain effect. Document alternatives in an ADR before editing the route. Gate: TEST test_chat_replay.py (new) test_durable_runtime.py. Cover lost response, simultaneous submissions, conflicting input, owner isolation and old callers. A matching replay yields one logical run and at most one completed turn.

### 07. Make installs reproducible (A6, P2)

Read backend/pyproject.toml and requirements.txt. Pick one authoritative dependency declaration and generate a tested locked deployment set for the supported Python/platform. Preserve the existing installation entry point. Use a fresh environment and disposable stores to test installation, migrations, startup, shutdown and resumption of an existing-format checkpoint. Save the resolved versions and repeatable update command. Gate: use the clean interpreter for TEST test_durable_runtime.py test_team_recovery.py, then run pip check. Review dependency upgrades separately from locking the known baseline.

### 08. Measure Brain retrieval before changing search (A5, P2)

Read brain/retrieval.py, brain/service.py and test_brain.py. Create a reproducible benchmark with fixed seed, three corpus sizes, labeled authorized passages, an unauthorized source, rare identifiers and paraphrases. Compare exact hybrid search with lexical-only search under identical grants. Record recall@k, p50/p95, peak allocation, machine, embedding model and cold versus warm conditions. Gate: TEST test_brain.py test_knowledge_retrieval.py plus the benchmark command documented alongside its fixture. Require zero unauthorized and stale citations. Record results before proposing any index change. Select an optimization only if measured cost breaches an agreed target and scoped recall survives.

### 09. Measure the actual agent workflow (A7, P2)

Read agents/qa_agent.py, evals/runner.py, the evaluation README and P13. Capture provider usage when supplied and represent unavailable usage as unknown. Aggregate root and child calls once, including failed or cancelled attempts. Keep content out of metrics. Gate: TEST test_evals.py test_team_api.py. Script an absent-usage response, a multi-child run and a provider failure. Existing callers still receive the same answer and tool calls. For the live gate use P13's 20 human-reviewed cases and match prompt, model and grants for comparisons. Record latency, correctness, citations, unsupported claims and action receipts. Keep the gate open while review or model access is pending.

## Completion and decision record

Run the full backend suite using TEST backend/tests (directory argument from repository root). For release verification run npm --prefix frontend test and npm --prefix frontend run build. Record failures, retry conditions and synthetic versus live evidence. Confirm the memory boundary by reviewing the diff and running the existing memory regression suites as part of that full gate. For each accepted architectural decision, record the failure it addresses, alternatives, consequence, compatibility and a measurable reason to revisit it. Keep FastAPI, explicit LangGraph transitions and single-owner SQLite as the baseline. Consider a different database, queue or agent abstraction when measured contention, deployment requirements or model evaluations justify the operational cost.

Planning references: Ask Matt routed this task to codebase-design and to-tickets. Agents Best Practices v1.18.0 informed the dispatch, recovery, scope and measurement gates. The upstream revision check was unavailable; this plan uses the installed snapshot.
