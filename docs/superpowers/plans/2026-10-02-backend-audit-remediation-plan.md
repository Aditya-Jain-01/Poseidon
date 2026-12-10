# Poseidon Backend Audit Remediation Implementation Plan

**Date:** 2026-10-02  
**Status:** Proposed companion plan to Revision 5  
**Scope:** `backend/app/`, `backend/tests/`, and backend dependency/configuration files only

## Objective

Bring the current Poseidon backend to the safety, durability, and isolation guarantees described by Revision 5 while retaining LangGraph as the execution engine.

The implementation order is intentionally different from the feature order in Revision 5. Identity, database migrations, durable approvals, and user-scoped tool storage must be complete before Slack, additional Telegram users, plugins, or broader multi-agent support are enabled.

## Confirmed Baseline

- The current LangGraph loop is functional but compiled without a checkpointer.
- Approval state and trajectory data are held in process memory.
- Episodic memory persists in SQLite and uses sqlite-vec when available.
- Semantic memory persists in SQLite and uses FTS5/BM25.
- Procedural memory is stored as global `*.SKILL.md` files.
- Memory retrieval is injected into the system prompt before inference.
- CRM, calendar, notes, and reminders are stored in shared JSON files without `user_id` isolation.
- Web and memory APIs accept caller-supplied `user_id` values without authentication.
- Static tool tiers are enforced, but the taint-aware policy engine is not used by graph routing.
- Only the first tool call from a multi-tool model response is executed.
- The installed environment uses Python 3.10.11. Revision 5 requires Python 3.11+.
- `langgraph-checkpoint-sqlite`, `aiosqlite`, `croniter`, and `tiktoken` are absent from the current environment.
- An isolated audit run passed 69 selected backend tests and failed one Telegram agent-routing test.

## Architectural Decisions

1. Retain LangGraph as the execution engine.
2. Use `AsyncSqliteSaver` because the application executes the graph with `ainvoke`/async FastAPI handlers. Do not use synchronous `SqliteSaver` on the async path.
3. Treat Poseidon's application tables and LangGraph checkpoint tables as separate concerns, even if they share one SQLite file.
4. Make the authenticated actor identity server-owned. The model and request body cannot choose `user_id`, channel trust, approval state, or tool permissions.
5. Pass a trusted `ToolExecutionContext` beside model-generated tool arguments.
6. Make all persistent personal data user-scoped before adding more channels.
7. Treat in-process tool execution as trusted-code execution. The existing `SandboxGuard` is a validation and timeout layer, not an isolation boundary for untrusted plugins.
8. Keep LangChain message conversion inside `orchestration/` and `agents/qa_agent.py`.

## Target Boundaries

```text
Authenticated gateway
    -> InboundEvent + ActorContext
    -> LangGraph orchestration and policy
    -> ToolExecutionContext + validated ToolCall
    -> user-scoped repositories
    -> SQLite

LangGraph checkpointing
    -> AsyncSqliteSaver
    -> durable graph state and interrupts

Poseidon operational data
    -> explicit schema migrations
    -> approvals, users, agents, memories, tools, audit events
```

## Phase 0: Reproducible Runtime and Test Foundation

### Task 0.1: Pin the supported runtime

**Files:** `backend/requirements.txt`, `.env.example`, backend setup documentation

- Move the development/runtime baseline to Python 3.11 or newer.
- Replace broad minimum-only dependency declarations with tested compatible ranges or a lock file.
- Add `langgraph-checkpoint-sqlite` and `aiosqlite`.
- Add `croniter` and `tiktoken` only when their dependent features are implemented.
- Add a startup version/feature check for required SQLite capabilities: JSON1, FTS5, WAL, and sqlite-vec availability.

**Acceptance:** A clean Python 3.11 environment installs deterministically and imports the app without creating production data.

### Task 0.2: Add Poseidon-owned models

**Files:** create `backend/app/models.py`; update gateways, memory interfaces, `agents/qa_agent.py`, and orchestration adapters

Models:

- `ActorContext`
- `InboundEvent`
- `Message`
- `ToolCall`
- `ToolResult`
- `ToolExecutionContext`
- `AgentDefinition`
- `ApprovalDecision`

LangChain conversion methods should live in a boundary adapter rather than on storage/domain models.

**Acceptance:** No module under `gateway/`, `memory/`, `security/`, `tools/`, or `db/` imports `langchain_core`.

### Task 0.3: Create schema migrations and isolated tests

**Files:** create `backend/app/db/`, `backend/tests/conftest.py`, and migration tests

- Add a connection factory applying `journal_mode=WAL`, `foreign_keys=ON`, and `busy_timeout=5000`.
- Add a monotonic `schema_migrations` table and idempotent migrations.
- Create initial tables for identities, approvals, agents, usage, audit events, tasks, lists, calendar events, and scheduled jobs.
- Make all repositories accept an injected connection factory or database path.
- Redirect every test to a temporary database and temporary storage directory.

**Acceptance:** Tests never read or mutate `memory-store/state.db`, `notes.json`, `calendar.json`, `crm_data.json`, or real agent files.

## Phase 1: Identity, Authorization, and User Isolation

### Task 1.1: Introduce authenticated actor resolution

**Files:** create `backend/app/security/identity.py`; update `gateway/web_adapter.py`, `gateway/memory_adapter.py`, `gateway/agents_adapter.py`

- Resolve `ActorContext` from a server-validated API token or explicitly configured local development identity.
- Remove caller authority over `user_id` and `channel`.
- Bind memory, approval, trajectory, and agent-management endpoints to the actor.
- Define separate operator permissions for agent/configuration changes.

**Acceptance:** Cross-user reads, writes, approval resolution, and trajectory access fail even when a caller knows another user's IDs.

### Task 1.2: Migrate JSON tools to user-scoped SQLite repositories

**Files:** create repositories under `backend/app/db/`; update notes, calendar, and CRM tools

- Every row contains `user_id`.
- Every query and mutation includes `user_id` in its predicate.
- Use transactions for mutations and uniqueness constraints for deduplication.
- Build an idempotent importer for existing JSON files; retain backups until migration verification passes.
- Pass `ToolExecutionContext` out of band from model arguments.

**Acceptance:** Concurrent writes do not lose data, and two users cannot observe or mutate each other's records.

### Task 1.3: Harden Telegram identity and delivery

**Files:** update `gateway/telegram_adapter.py`; add gateway persistence tests

- Fail closed when Telegram is enabled without an allowlist or pairing policy.
- Persist and deduplicate Telegram `update_id` values.
- Persist the polling offset.
- Separate ingestion from agent execution with a bounded internal queue or task supervisor.
- Await poller shutdown in the FastAPI lifespan.

**Acceptance:** Restarting the process does not repeat a previously completed Telegram side effect.

## Phase 2: Durable LangGraph Execution and Approvals

### Task 2.1: Implement SQLite-backed approvals

**Files:** rewrite `orchestration/approval_store.py`; add approval repository and tests

Approval rows must include:

- `approval_id`, `run_id`, `user_id`, and `tool_call_id`
- tool name and canonical arguments
- `pending`, `approved`, `denied`, or `expired` status
- created and expiry timestamps
- resolver identity and resolution timestamp

Resolution must use an atomic conditional update. A second resolution, wrong user, or expired request must not execute the tool.

**Acceptance:** Pending approval survives process recreation; wrong-user, expiry, and double-submit tests pass.

### Task 2.2: Add async LangGraph checkpointing and native interrupts

**Files:** update `orchestration/graph.py`, application lifespan, dependencies, checkpoint tests

- Use `AsyncSqliteSaver` from `langgraph.checkpoint.sqlite.aio`.
- Manage the checkpointer connection through application lifespan.
- Compile the graph through an injectable `get_graph()` factory.
- Use `thread_id=run_id` consistently.
- Call `interrupt()` inside the approval node and resume through `Command(resume=...)`.
- Persist the domain approval row before exposing an interrupt.
- Keep side effects after the interrupt boundary so node replay cannot duplicate them.

**Acceptance:** A run pauses, the process is recreated, the same run resumes, and its tool executes exactly once.

### Task 2.3: Correct graph state and tool-call handling

**Files:** update `orchestration/state.py`, `orchestration/graph.py`, `agents/qa_agent.py`

- Replace `current_tool_call` with a pending-call queue or deterministic batch model.
- Emit one `ToolMessage` for every tool call ID.
- Route suspicious guarded writes to the same interrupt path as approval-required tools.
- Store memory context in per-run graph state rather than `MemoryEngine._last_context`.
- Define reducer semantics for every collection field; avoid returning full accumulated lists where append reducers are expected.
- Validate tool arguments against the registered JSON schema before invocation.

**Acceptance:** Multiple tool calls, suspicious-note approval, malformed arguments, denial, and limit termination have integration tests.

## Phase 3: Unified Security and Tool Policy

### Task 3.1: Make the registry authoritative

**Files:** update `tools/registry.py`, `tools/mcp_manager.py`

Required metadata:

- `name`
- `schema`
- `tier`
- `has_side_effects`
- trusted implementation provenance
- timeout
- allowed agents

Validate registrations at startup. Reject model-visible internal fields such as approval overrides. Default new MCP/plugin tools to approval-required until reviewed.

**Acceptance:** Invalid or unclassified tools cannot start the application or enter the model tool list.

### Task 3.2: Use one policy decision in graph routing

**Files:** create `security/policy.py`; consolidate relevant logic from `taint.py`, `risk_analyzer.py`, and graph routing

- Compute `allow`, `guard`, `require_approval`, or `deny` from actor, tool metadata, taint, agent permissions, and limits.
- Keep `RiskAnalyzer` as an explanation/audit formatter.
- Propagate taint from retrieved memory and external tool output, not only the inbound channel.
- Record the policy decision and reasons in the audit trail.

**Acceptance:** Tainted side effects always require approval; read-only tools follow the documented policy; unknown tools fail closed.

### Task 3.3: Clarify the sandbox trust boundary

**Files:** rename/document `security/sandbox.py`; update plugin/MCP execution path

- Describe the current implementation as an in-process execution guard.
- Permit only trusted native handlers in process.
- Run untrusted third-party plugin code in a separate process/container with explicit filesystem and network capabilities.
- Ensure sync timeouts cannot leave an untracked side effect running without an idempotency key.

**Acceptance:** Documentation and code do not claim in-process Python execution provides adversarial isolation.

## Phase 4: Memory Correctness and Lifecycle

### Task 4.1: Create a single retrieval interface

**Files:** create `memory/retrieval.py`; update episodic and semantic stores

- Perform user pre-filtering before vector ranking.
- Combine semantic FTS5 and vector results with Reciprocal Rank Fusion.
- Include provenance, score components, lifecycle state, and taint in each hit.
- Add deterministic test embeddings and retrieval fixtures.
- Avoid silently returning unrelated recent facts when FTS queries fail.

**Acceptance:** Ranking, user isolation, deletion, fallback, and deterministic retrieval tests pass.

### Task 4.2: Implement memory lifecycle

**Files:** update semantic/episodic stores, embedding service, and consolidation

- Require `user_id` for update, forget, and re-embed operations.
- Track embedding model/version/dimension.
- Queue or explicitly run re-embedding when content/model changes.
- Make the human-readable memory export user-specific.
- Make procedural skills user-scoped or explicitly operator-owned.
- Prevent duplicate consolidation jobs and mark events consolidated only after all writes commit.

**Acceptance:** Updating a fact changes retrieval, forgotten facts disappear, failed consolidation remains retryable, and users remain isolated.

### Task 4.3: Bound prompt assembly

**Files:** update `memory/memory_engine.py`

- Apply per-tier result and token budgets.
- Deduplicate session, episodic, and semantic content.
- Define ordering and truncation rules.
- Make session identity include user, channel, and thread.
- Remove global `_last_context` mutable state.

**Acceptance:** Concurrent requests return their own memory metadata and prompt size remains within configured limits.

## Phase 5: Agents and Additional Channels

### Task 5.1: Stabilize agent definitions and routing

**Files:** create DB-backed agent repository; update `soul.py` and `orchestration/router.py`

- Import existing soul files into versioned DB records or treat files as read-only seed definitions.
- Validate model preset and tool allowlist at creation time.
- Remove implicit "empty allowlist means all tools" for user-created agents; require an explicit full-access policy.
- Make routing use an injected agent repository rather than a module-global cache.
- Correct the failing explicit Telegram agent-selection test.

**Acceptance:** Agent creation, reload, explicit mention, directive routing, deletion, and permission filtering pass without global-cache ordering effects.

### Task 5.2: Add Slack only after shared gateway contracts are stable

**Files:** create `gateway/slack_adapter.py`; create gateway event/idempotency services

- Verify Slack signatures and timestamps.
- Handle URL verification, retries, duplicate event IDs, bot-message suppression, and thread identity.
- Normalize Slack into the same authenticated `InboundEvent` contract.

**Acceptance:** Duplicate Slack deliveries produce one run and one set of side effects.

## Phase 6: Auditability and Release Gate

### Task 6.1: Persist audit events and usage

- Replace in-memory trajectories with bounded, user-owned audit events.
- Use the same DLP service for replies, tool/audit payloads, and exported traces.
- Record model, token usage, estimated cost, policy decisions, approvals, and tool outcomes.
- Add retention and deletion rules.

### Task 6.2: Create the backend release gate

**Files:** create `backend/scripts/run_gate.py`; add deterministic integration suites

Gate categories:

- schema/migration idempotency
- cross-user isolation
- approval restart/double-submit safety
- checkpoint restart/resume
- multi-tool correctness
- taint escalation
- memory lifecycle and retrieval
- Telegram/Slack deduplication
- agent permission enforcement

**Acceptance:** The gate runs offline in an isolated directory and leaves the real `memory-store/` unchanged.

## Delivery Sequence

| Milestone | Included work | Exit criterion |
|---|---|---|
| M0: Reproducible foundation | 0.1-0.3 | Clean Python 3.11 install; isolated tests; migrations repeat safely |
| M1: Safe identity and data | 1.1-1.3 | No caller-selected identity; personal data is user-scoped; Telegram deduplicates |
| M2: Durable execution | 2.1-2.3 | Restart-safe approval and checkpoint resume; multi-tool flow correct |
| M3: Enforced policy | 3.1-3.3 | Registry and taint policy are the only tool execution gate |
| M4: Reliable memory | 4.1-4.3 | Hybrid retrieval, lifecycle, prompt budgets, and concurrency isolation pass |
| M5: Extensibility | 5.1-5.2 | Stable agent routing and one securely authenticated additional channel |
| M6: Release readiness | 6.1-6.2 | Offline release gate passes and audit data is durable and scoped |

## First Three Engineering Tasks

1. **Foundation PR:** Python 3.11 baseline, pinned dependencies, Poseidon models, database connection factory, migrations, and isolated `conftest.py`.
2. **Identity/data PR:** authenticated `ActorContext`, endpoint ownership enforcement, and user-scoped SQLite migration for notes/calendar/CRM.
3. **Durability PR:** SQLite approval repository plus `AsyncSqliteSaver`, LangGraph interrupts, restart-resume tests, and exactly-once tool execution protection.

Do not begin Slack, general plugins, or broader multi-agent work until these three tasks pass their acceptance criteria.
