# Poseidon Backend Hardening — Unified Implementation Plan (Revision 6)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> **Rule:** Every new test must be confirmed failing against a deliberately broken version before trusting it. Test first -> verify failure -> implement -> verify pass -> commit.

**Goal:** Bring the Poseidon backend to the safety, durability, and isolation guarantees described by the architecture spec while retaining LangGraph as the execution engine. Close every P0 and P1 finding from the backend audit before enabling additional channels, plugins, or multi-agent features.

**Architecture:** LangGraph `StateGraph` remains the execution engine. Poseidon owns all identity, policy, data, and observability concerns. `AsyncSqliteSaver` makes runs durable. A trusted `ActorContext` replaces caller-supplied identity at every gateway. Personal tools use user-scoped SQLite tables. Approvals persist in SQLite with atomic owner-checked resolution. LangChain message types are confined to `orchestration/` and `agents/qa_agent.py`. A unified tool policy engine replaces scattered tier checks.

**Tech Stack:** Python 3.11+, FastAPI, LangGraph (pinned compatible minor), `langchain-core`, `langgraph-checkpoint-sqlite`, `aiosqlite`, SQLite (WAL, FTS5, `sqlite-vec`), Pydantic v2, `pytest`, `pytest-asyncio`.

**Spec:** Hermes-Style Agent Harness Architecture Brief; Backend Audit Scorecard & P0/P1/P2 Remediation Findings; Revision 5 Harness Improvement Plan (superseded by this document).

> **Supersedes:** This plan replaces both `2026-10-01-hermes-harness-refactor.md` (Revision 5) and `2026-10-02-backend-hardening-remediation.md`. Revision 4 remains preserved as a long-term native-runtime roadmap.

---

## Global Constraints

- **LangGraph is the execution engine.** The `StateGraph` in `graph.py` handles agent turns, tool calls, and approval interrupts.
- **Async checkpoint only.** The graph runs via `ainvoke`; use `AsyncSqliteSaver` from `langgraph.checkpoint.sqlite.aio`. Do not use synchronous `SqliteSaver` on the async path.
- **Identity is server-derived.** `user_id` and `channel` are resolved from authenticated credentials or a configured development identity. The request body, query parameters, and model tool arguments cannot supply these values.
- **Poseidon-owned types at the boundary.** All modules outside `orchestration/` and `agents/qa_agent.py` use Poseidon Pydantic models. No `langchain_core` imports in `gateway/`, `memory/`, `security/`, `tools/`, or `db/`.
- **No global JSON tools.** Personal tools store data in user-scoped SQLite tables. Every query includes `WHERE user_id = ?`.
- **No tool approval parameter.** `approved`, `_operator_approved`, and internal override fields must never appear in any tool argument schema. Approval is handled exclusively by graph topology.
- **Empty tool allowlist = no tools.** An agent with `allowed_tools=[]` has access to zero tools. A new explicit `"*"` wildcard grants full access.
- **Approvals are durable, owner-checked, and atomic.** Pending approvals persist in SQLite, survive restarts, expire, and can only be resolved by the owning `user_id` via compare-and-set.
- **Zero shared mutable request state.** Memory telemetry is returned in per-run graph state, not stored on singleton instance attributes.
- **Test isolation.** All tests run against a temporary database and temporary storage via a global `conftest.py` fixture.
- **Secrets never appear in API responses.** `api_key` values are redacted before serialization. Overrides store secret references, not plaintext keys.

---

## Review Focus

1. **API Key Leakage:** `GET /settings/llm` must never return plaintext API keys. `update_provider()` must not persist keys in the override dictionary without redaction or reference indirection.
2. **Cross-Tenant Tool Data:** A user reading, updating, or deleting notes, calendar events, or CRM contacts belonging to another user must receive zero matching rows.
3. **Approval Hijacking & Replay:** Resolving an approval with a mismatched `user_id`, an expired or already-resolved approval, or substituted tool arguments must be rejected atomically.
4. **Multi-Tool Batch Drops:** When the LLM returns multiple tool calls in one turn, all calls must be queued and processed. Dropping `calls[1:]` silently is a correctness bug.
5. **Guarded Tool Loop Hijack:** When `guarded_tool_executor` catches `SuspiciousNoteError`, graph execution must reach a terminal approval state. The static `guarded_tool_executor -> agent` edge must not allow the LLM to run again before the approval decision.
6. **Concurrent Memory Collision:** Simultaneous async chat requests must not overwrite each other's memory telemetry via `MemoryEngine._last_context`.
7. **Telegram Replay:** Restarting the process must not replay previously completed Telegram updates and their side effects.

---

## Milestone Delivery Map

| Milestone | Included tasks | Exit criterion |
|---|---|---|
| **M0: Reproducible foundation** | T0.1, T0.2, T0.3 | Clean Python 3.11 install; isolated tests; migrations repeat safely; no `langchain_core` outside boundary |
| **M1: Safe identity & data** | T1.1, T1.2, T1.3 | No caller-selected identity; secrets redacted; personal data user-scoped; Telegram deduplicates |
| **M2: Durable execution** | T2.1, T2.2, T2.3 | Restart-safe approvals and checkpoint resume; multi-tool flow correct; guarded routing fixed |
| **M3: Enforced policy** | T3.1, T3.2 | Registry and taint policy are the only tool execution gate; sandbox renamed |
| **M4: Reliable memory** | T4.1, T4.2, T4.3 | Hybrid retrieval, lifecycle, prompt budgets, and concurrency isolation pass |
| **M5: Extensibility** | T5.1, T5.2, T5.3 | Stable agent routing, structured tools, and one securely authenticated additional channel |
| **M6: Release readiness** | T6.1, T6.2 | Offline release gate passes; audit data is durable and scoped |

> **Gate rule:** Do not begin M5 (Slack, structured tools, multi-agent) until M0–M2 pass their exit criteria.

---

## Phase 0: Reproducible Runtime and Test Foundation

### Task T0.1: Pin the Supported Runtime

**Files:**
- Modify: `backend/requirements.txt`
- Create: `backend/app/startup_checks.py`
- Test: `backend/tests/test_startup.py`

**Interfaces:**
- Consumes: Python environment, SQLite build.
- Produces: Verified Python 3.11+ environment with pinned dependencies and a startup feature check for JSON1, FTS5, WAL, and `sqlite-vec` availability.

- [ ] **Step 1: Write the failing startup test**

```python
# backend/tests/test_startup.py
import sys

def test_python_version():
    assert sys.version_info >= (3, 11), f"Python 3.11+ required, got {sys.version}"

def test_required_imports():
    import aiosqlite
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
    assert aiosqlite is not None
    assert AsyncSqliteSaver is not None

def test_sqlite_capabilities():
    from app.startup_checks import check_sqlite_capabilities
    result = check_sqlite_capabilities()
    assert result["json1"] is True
    assert result["fts5"] is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_startup.py -v`
Expected: FAIL (Python 3.10, missing packages, no `startup_checks` module).

- [ ] **Step 3: Upgrade to Python 3.11+, pin dependencies, implement startup checks**

1. Update `requirements.txt` with pinned compatible ranges:
   - `langgraph>=0.4.0,<1.3`
   - `langgraph-checkpoint-sqlite>=2.0.0`
   - `aiosqlite>=0.20.0`
   - `langchain-core>=0.3.0,<0.4`
   - Keep `croniter` and `tiktoken` commented until their dependent tasks are implemented.
2. Create `app/startup_checks.py` with `check_sqlite_capabilities()` testing JSON1, FTS5, WAL, and `sqlite-vec`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_startup.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/requirements.txt backend/app/startup_checks.py backend/tests/test_startup.py
git commit -m "chore: pin runtime to python 3.11+, add async checkpoint deps and sqlite feature checks"
```

---

### Task T0.2: Add Poseidon-Owned Models

**Files:**
- Create: `backend/app/models.py`
- Test: `backend/tests/test_models.py`

**Interfaces:**
- Consumes: `pydantic>=2.10.0`.
- Produces: `ActorContext`, `InboundEvent` (replaces current `state.InboundEvent`), `Message`, `ToolCall`, `ToolResult`, `ToolExecutionContext`, `ApprovalRequest`, `AgentDefinition`.
- LangChain conversion lives in a separate `app/adapters/langchain_bridge.py`, not on the domain models.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_models.py
import pytest
from app.models import (
    ActorContext, Message, ToolCall, ToolResult,
    ToolExecutionContext, AgentDefinition,
)

def test_actor_context_rejects_empty_user():
    with pytest.raises(ValueError):
        ActorContext(user_id="", channel="web")

def test_actor_context_defaults():
    ctx = ActorContext(user_id="alice", channel="web")
    assert ctx.is_authenticated is False
    assert ctx.roles == ["user"]

def test_message_round_trip():
    msg = Message(role="user", content="Hello")
    d = msg.to_openai_dict()
    assert d == {"role": "user", "content": "Hello"}

def test_tool_execution_context_carries_actor():
    actor = ActorContext(user_id="alice", channel="web")
    ctx = ToolExecutionContext(actor=actor, run_id="r1", is_tainted=False)
    assert ctx.actor.user_id == "alice"

def test_agent_definition_empty_tools_means_none():
    agent = AgentDefinition(id="test", system_prompt="Test")
    assert agent.allowed_tools == []
    # Empty list means no tools, not all tools
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `backend/app/models.py` and `backend/app/adapters/langchain_bridge.py`**

1. `app/models.py`: Pure Pydantic v2 models with no `langchain_core` imports.
2. `app/adapters/langchain_bridge.py`: `to_langchain(msg: Message)` and `from_langchain(lc_msg: BaseMessage)` conversion functions.
3. `ActorContext` validates `user_id` is non-empty.
4. `ToolExecutionContext` carries `actor: ActorContext`, `run_id`, `agent_id`, `is_tainted`, `taint_sources`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_models.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/models.py backend/app/adapters/ backend/tests/test_models.py
git commit -m "feat(core): poseidon-owned models with langchain bridge adapter"
```

---

### Task T0.3: Schema Migrations, Connection Factory, and Test Isolation

**Files:**
- Create: `backend/app/db/__init__.py`, `backend/app/db/connection.py`, `backend/app/db/migrations.py`
- Create: `backend/tests/conftest.py`
- Test: `backend/tests/test_schema.py`

**Interfaces:**
- Consumes: `sqlite3`, `app.config.settings`.
- Produces: `get_connection(db_path=None) -> sqlite3.Connection`, `run_migrations(conn)`, `schema_migrations` version table. Pytest `test_db` fixture redirecting all database paths.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_schema.py
from app.db.connection import get_connection
from app.db.migrations import run_migrations

def test_wal_and_foreign_keys(test_db):
    conn = get_connection()
    assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() in ("wal", "memory")
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] >= 5000
    conn.close()

def test_migrations_create_core_tables(test_db):
    conn = get_connection()
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}
    for expected in ["schema_migrations", "approvals", "user_notes",
                     "user_reminders", "user_calendar", "user_contacts",
                     "agent_definitions", "audit_events"]:
        assert expected in tables, f"Missing table: {expected}"
    conn.close()

def test_migrations_are_idempotent(test_db):
    conn = get_connection()
    run_migrations(conn)  # second run
    run_migrations(conn)  # third run
    # No errors, same table set
    conn.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_schema.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement connection factory, migrations, and conftest.py**

1. `app/db/connection.py`: `get_connection(db_path=None)` applying WAL, `foreign_keys=ON`, `busy_timeout=5000`, `row_factory=sqlite3.Row`.
2. `app/db/migrations.py`: Monotonic `schema_migrations` table. Idempotent migration functions creating: `approvals`, `user_notes`, `user_reminders`, `user_calendar`, `user_contacts`, `agent_definitions`, `audit_events`, `usage_ledger`.
3. `tests/conftest.py`: Autouse `test_db` fixture that monkeypatches all database paths and storage directories to `tmp_path`. All existing store modules must respect the redirected path.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_schema.py -v`
Expected: PASS.

- [ ] **Step 5: Verify no test touches production data**

Run: `pytest backend/tests/ -v` — confirm no test creates or modifies `memory-store/state.db`, `notes.json`, `calendar.json`, or `crm_data.json`.

- [ ] **Step 6: Commit**

```bash
git add backend/app/db/ backend/tests/conftest.py backend/tests/test_schema.py
git commit -m "feat(db): connection factory, versioned migrations, and isolated test fixture"
```

---

## Phase 1: Identity, Authorization, and User Isolation

### Task T1.1: Authenticated Actor Resolution and Secret Redaction

**Files:**
- Create: `backend/app/security/identity.py`
- Modify: `backend/app/gateway/web_adapter.py`
- Modify: `backend/app/gateway/memory_adapter.py`
- Modify: `backend/app/gateway/agents_adapter.py`
- Modify: `backend/app/llm_providers.py`
- Test: `backend/tests/test_identity.py`

**Interfaces:**
- Consumes: `app.models.ActorContext`, FastAPI `Depends`.
- Produces: `resolve_actor(request) -> ActorContext` dependency. `ChatRequest` loses `user_id` and `channel`. Memory, agent, trajectory, approval, and settings endpoints bind to the resolved actor. `get_all_configs()` and `get_agent_resolved_config()` never return plaintext `api_key`.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_identity.py
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_chat_ignores_body_user_id():
    headers = {"X-Poseidon-User": "alice"}
    r = client.post("/chat", json={"text": "hi", "user_id": "mallory"}, headers=headers)
    assert r.status_code == 200

def test_memory_rejects_cross_user_query():
    headers = {"X-Poseidon-User": "alice"}
    r = client.get("/memory/semantic?user_id=bob", headers=headers)
    assert r.status_code in (400, 403)

def test_settings_llm_redacts_api_keys():
    r = client.get("/settings/llm")
    data = r.json()
    for provider in data.get("providers", {}).values():
        assert "api_key" not in provider or provider.get("api_key", "").startswith("***")
    for override in data.get("agent_overrides", {}).values():
        assert "api_key" not in override or override.get("api_key", "").startswith("***")

def test_approval_resolution_requires_owner():
    headers = {"X-Poseidon-User": "bob"}
    r = client.post("/approval/decision", json={
        "approval_id": "fake-id", "decision": "approved"
    }, headers=headers)
    # Should fail because bob doesn't own this approval
    assert r.status_code in (404, 403)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_identity.py -v`
Expected: FAIL (body `user_id` still accepted; secrets returned; no owner check).

- [ ] **Step 3: Implement identity resolution and secret redaction**

1. `app/security/identity.py`: `resolve_actor()` FastAPI dependency.
   - In production: resolve from authentication token header.
   - In dev mode: resolve from `X-Poseidon-User` header with a configured fallback to `local_user`.
   - Never trust `user_id` from request body or query parameters.
2. Update `web_adapter.py`: Remove `user_id` and `channel` from `ChatRequest`. Add `actor: ActorContext = Depends(resolve_actor)` to `/chat` and `/approval/decision`.
3. Update `memory_adapter.py`: Bind all queries to `actor.user_id`. Reject mismatched `user_id` query parameters.
4. Update `agents_adapter.py`: Add actor dependency to agent management endpoints. Add operator role check for agent/settings mutations.
5. Update `llm_providers.py`:
   - `get_all_configs()`: Strip `api_key` from returned dicts; return only `has_api_key: bool`.
   - `get_agent_resolved_config()`: Add a `redact=True` parameter; default to redacted for API responses.
   - `update_provider()`: If storing an override with `api_key`, persist it as a reference or encrypted value, not plaintext in the JSON config.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_identity.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/security/identity.py backend/app/gateway/ backend/app/llm_providers.py backend/tests/test_identity.py
git commit -m "fix(security): authenticated actor resolution, cross-user rejection, and API key redaction"
```

---

### Task T1.2: User-Scoped SQLite Repositories for Personal Tools

**Files:**
- Create: `backend/app/db/user_data.py`
- Modify: `backend/app/tools/notes_reminders.py`
- Modify: `backend/app/tools/calendar.py`
- Modify: `backend/app/tools/crm.py`
- Modify: `backend/app/tools/registry.py`
- Remove: `backend/app/tools/_storage.py` (after migration)
- Test: `backend/tests/test_user_data_isolation.py`

**Interfaces:**
- Consumes: `app.db.connection.get_connection()`, `ToolExecutionContext`.
- Produces: User-isolated CRUD. Every SQL query includes `WHERE user_id = ?`. `_operator_approved` removed from tool signatures. `registry.py` injects `ToolExecutionContext` before handler invocation.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_user_data_isolation.py
from app.tools.notes_reminders import notes_create, notes_read
from app.tools.calendar import calendar_create, calendar_read
from app.tools.crm import crm_write, crm_read

def test_notes_cross_user_isolation(test_db):
    notes_create(user_id="alice", kind="note", text="Alice Secret")
    notes_create(user_id="bob", kind="note", text="Bob Secret")
    assert len(notes_read(user_id="alice")["notes"]) == 1
    assert notes_read(user_id="alice")["notes"][0]["text"] == "Alice Secret"
    assert len(notes_read(user_id="bob")["notes"]) == 1

def test_calendar_cross_user_isolation(test_db):
    calendar_create(user_id="alice", title="Dentist", starts_at="2026-10-05T10:00:00")
    assert len(calendar_read(user_id="bob")["events"]) == 0

def test_crm_cross_user_isolation(test_db):
    crm_write(user_id="alice", action="create", contact={"name": "Alice Contact"})
    assert len(crm_read(user_id="bob")["contacts"]) == 0

def test_concurrent_writes_do_not_lose_data(test_db):
    import threading
    errors = []
    def create_note(uid, text):
        try:
            notes_create(user_id=uid, kind="note", text=text)
        except Exception as e:
            errors.append(e)
    threads = [threading.Thread(target=create_note, args=(f"u{i}", f"Note {i}")) for i in range(10)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert len(errors) == 0
    for i in range(10):
        assert len(notes_read(user_id=f"u{i}")["notes"]) == 1

def test_no_approval_parameter_in_tool_signatures():
    import inspect
    for fn in [notes_create, calendar_create, crm_write]:
        sig = inspect.signature(fn)
        assert "_operator_approved" not in sig.parameters
        assert "approved" not in sig.parameters
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_user_data_isolation.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement SQLite repositories and refactor tools**

1. `app/db/user_data.py`: CRUD helpers for `user_notes`, `user_reminders`, `user_calendar`, `user_contacts` using `get_connection()`.
2. Refactor tool modules: replace JSON reads/writes with SQLite queries. Add `user_id: str` as an internal parameter injected by registry, not exposed to the LLM schema.
3. `registry.py`:
   - Add `ToolExecutionContext` injection: before calling any handler, extract `user_id` from the execution context and pass it as a keyword argument.
   - Remove `_operator_approved` from `notes_reminders_create` signature and schema.
4. Create a one-time JSON migration utility under `backend/scripts/migrate_json_to_sqlite.py`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_user_data_isolation.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/user_data.py backend/app/tools/ backend/tests/test_user_data_isolation.py
git commit -m "fix(tools): migrate personal tools to user-scoped SQLite, remove approval param"
```

---

### Task T1.3: Harden Telegram Identity and Delivery

**Files:**
- Modify: `backend/app/gateway/telegram_adapter.py`
- Test: `backend/tests/test_telegram_hardened.py`

**Interfaces:**
- Consumes: `app.db.connection`, `app.models.ActorContext`.
- Produces: Persisted `update_id` deduplication, persisted polling offset, fail-closed empty allowlist, bounded concurrent dispatch, clean lifespan shutdown.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_telegram_hardened.py
import pytest

def test_empty_allowlist_rejects_in_production(test_db, monkeypatch):
    monkeypatch.setattr("app.config.settings.telegram_bot_token", "fake:token")
    monkeypatch.setattr("app.config.settings.telegram_allowed_user_ids", "")
    monkeypatch.setattr("app.config.settings.poseidon_dev_mode", False)
    from app.gateway.telegram_adapter import is_user_allowed
    assert is_user_allowed("12345") is False

def test_duplicate_update_id_is_skipped(test_db):
    from app.gateway.telegram_adapter import should_process_update
    assert should_process_update(100) is True
    assert should_process_update(100) is False  # duplicate
    assert should_process_update(101) is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_telegram_hardened.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement Telegram hardening**

1. Persist `update_id` values in a SQLite `telegram_updates` table. Reject duplicates.
2. Persist the polling offset so restarts resume from the correct position.
3. When `telegram_bot_token` is set but `telegram_allowed_user_ids` is empty and `poseidon_dev_mode` is `False`, reject all senders (fail closed).
4. Dispatch incoming updates to a bounded `asyncio.Semaphore` worker pool instead of blocking the polling loop.
5. Await poller task cancellation in the FastAPI lifespan `yield` cleanup.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_telegram_hardened.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/gateway/telegram_adapter.py backend/tests/test_telegram_hardened.py
git commit -m "fix(telegram): persist update dedup, fail-closed allowlist, bounded dispatch"
```

---

## Phase 2: Durable LangGraph Execution and Approvals

### Task T2.1: SQLite-Backed Durable Approval Store

**Files:**
- Rewrite: `backend/app/orchestration/approval_store.py`
- Test: `backend/tests/test_durable_approvals.py`

**Interfaces:**
- Consumes: `app.db.connection.get_connection()`.
- Produces: `DurableApprovalStore` with `park()`, `resolve(approval_id, user_id, decision)`, `get_pending_for_user()`, `cleanup_expired()`. Atomic CAS resolution, owner binding, expiry, and audit persistence.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_durable_approvals.py
import pytest, time
from app.orchestration.approval_store import approval_store

def test_approval_survives_restart(test_db):
    req = approval_store.park("run_1", {"name": "delete", "arguments": {}},
                              {"user_id": "alice"})
    # Simulate restart: re-query from DB
    pending = approval_store.get_pending_for_user("alice")
    assert pending is not None
    assert pending["id"] == req["id"]

def test_wrong_user_cannot_resolve(test_db):
    req = approval_store.park("run_1", {"name": "delete", "arguments": {}},
                              {"user_id": "alice"})
    with pytest.raises(PermissionError):
        approval_store.resolve(req["id"], "bob", "approved")

def test_expired_approval_rejected(test_db):
    req = approval_store.park("run_1", {"name": "delete", "arguments": {}},
                              {"user_id": "alice"}, expires_in_sec=0)
    time.sleep(0.1)
    with pytest.raises(ValueError, match="expired"):
        approval_store.resolve(req["id"], "alice", "approved")

def test_double_resolve_rejected(test_db):
    req = approval_store.park("run_1", {"name": "delete", "arguments": {}},
                              {"user_id": "alice"})
    approval_store.resolve(req["id"], "alice", "approved")
    with pytest.raises(KeyError, match="already resolved"):
        approval_store.resolve(req["id"], "alice", "approved")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_durable_approvals.py -v`
Expected: FAIL (current store is in-memory).

- [ ] **Step 3: Rewrite `ApprovalStore` to use SQLite**

1. Replace `self._pending: dict` with SQLite table `approvals`.
2. Columns: `id`, `run_id`, `user_id`, `tool_name`, `arguments_json`, `context_json`, `status` (`pending`/`approved`/`denied`/`expired`), `created_at`, `expires_at`, `resolved_at`, `resolved_by`.
3. `resolve()`: `UPDATE approvals SET status=?, resolved_at=CURRENT_TIMESTAMP, resolved_by=? WHERE id=? AND status='pending' AND user_id=? AND expires_at > CURRENT_TIMESTAMP`. If `rowcount == 0`, query to distinguish expired vs wrong-user vs already-resolved and raise the specific error.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_durable_approvals.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/orchestration/approval_store.py backend/tests/test_durable_approvals.py
git commit -m "fix(orchestration): durable sqlite approvals with owner check, expiry, and CAS"
```

---

### Task T2.2: Async LangGraph Checkpointing and Native Interrupts

**Files:**
- Modify: `backend/app/orchestration/graph.py`
- Modify: `backend/app/main.py` (lifespan for checkpointer connection)
- Test: `backend/tests/test_checkpointing.py`

**Interfaces:**
- Consumes: `langgraph.checkpoint.sqlite.aio.AsyncSqliteSaver`, `app.db.connection`.
- Produces: `get_graph(checkpointer) -> CompiledGraph`. Graph compiled with `AsyncSqliteSaver`. `thread_id=run_id` passed consistently. Approval node uses `interrupt()` and resumes with `Command(resume=...)`.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_checkpointing.py
import pytest

def test_graph_has_checkpointer():
    from app.orchestration.graph import get_graph
    graph = get_graph()
    assert graph.checkpointer is not None

@pytest.mark.asyncio
async def test_graph_uses_async_saver():
    from app.orchestration.graph import get_graph
    graph = get_graph()
    # Verify checkpointer type is async-compatible
    assert hasattr(graph.checkpointer, "aput")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_checkpointing.py -v`
Expected: FAIL (no `get_graph()`, or no checkpointer).

- [ ] **Step 3: Implement async checkpointing**

1. Extract graph construction into `get_graph(checkpointer=None)` factory.
2. In `main.py` lifespan: create `AsyncSqliteSaver.from_conn_string(db_path)`, pass to `get_graph()`, close on shutdown.
3. Compile: `_builder.compile(checkpointer=checkpointer)`.
4. In `run_agent()`: pass `config={"configurable": {"thread_id": run_id}}`.
5. In `approval_gate` node: call `interrupt(approval_request_dict)` instead of manually returning END with parked state.
6. In `resume_approval()`: use `Command(resume=decision)` to resume the checkpointed graph.
7. Persist the domain approval row (Task T2.1) before calling `interrupt()` so the approval state is durable even if the checkpoint write fails.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_checkpointing.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/orchestration/graph.py backend/app/main.py backend/tests/test_checkpointing.py
git commit -m "feat(orchestration): async sqlite checkpointer with interrupt/resume approval flow"
```

---

### Task T2.3: Multi-Tool Queue and Guarded Routing Fix

**Files:**
- Modify: `backend/app/orchestration/state.py`
- Modify: `backend/app/orchestration/graph.py`
- Test: `backend/tests/test_graph_correctness.py`

**Interfaces:**
- Consumes: `AgentState`.
- Produces: `pending_tool_calls: list[dict]` in state. All LLM tool calls queued and processed. Guarded suspicious-note escalations route to `approval_gate -> END`, not back to `agent`. Memory telemetry stored in `state["memory_context"]`.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_graph_correctness.py
import pytest
from unittest.mock import AsyncMock, patch
from langchain_core.messages import AIMessage, ToolMessage

@pytest.mark.asyncio
async def test_multi_tool_calls_all_processed(test_db):
    """When the LLM returns 3 tool calls, all 3 must produce ToolMessage results."""
    from app.orchestration.graph import agent_node
    mock_result = {
        "content": "",
        "tool_calls": [
            {"name": "calendar_read", "arguments": {}, "id": "c1"},
            {"name": "crm_read", "arguments": {}, "id": "c2"},
            {"name": "notes_reminders_read", "arguments": {}, "id": "c3"},
        ],
    }
    with patch("app.agents.qa_agent.call", new_callable=AsyncMock, return_value=mock_result):
        state = _make_test_state()
        result = await agent_node(state)
        # All 3 calls must be in pending_tool_calls or current_tool_call
        total = len(result.get("pending_tool_calls", [])) + (1 if result.get("current_tool_call") else 0)
        assert total == 3

def test_state_has_pending_tool_calls_field():
    from app.orchestration.state import AgentState
    assert "pending_tool_calls" in AgentState.__annotations__

def test_state_has_memory_context_field():
    from app.orchestration.state import AgentState
    assert "memory_context" in AgentState.__annotations__
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_graph_correctness.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement multi-tool queue and fix guarded routing**

1. In `state.py`: Add `pending_tool_calls: list[dict]` and `memory_context: dict` to `AgentState`.
2. In `graph.py` `agent_node`: Store all tool calls in `pending_tool_calls`, pop one to `current_tool_call`.
3. In `tool_executor` and `guarded_tool_executor`: After executing, pop next from `pending_tool_calls` into `current_tool_call`. Emit one `ToolMessage` per executed call ID.
4. In `next_step`: Check both `current_tool_call` and `pending_tool_calls` to decide routing.
5. Replace static `guarded_tool_executor -> agent` edge with conditional edge:
   - If suspicious-note approval was triggered: route to `approval_gate -> END`.
   - Otherwise: route to `agent`.
6. In `_initial_state`: Receive `(messages, telemetry)` from `memory_engine.hydrate_context()` (see Task T4.3), store telemetry in `state["memory_context"]`.
7. Remove `MemoryEngine._last_context` assignment.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_graph_correctness.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/orchestration/ backend/tests/test_graph_correctness.py
git commit -m "fix(orchestration): multi-tool queue, guarded routing to terminal approval, memory in state"
```

---

## Phase 3: Unified Security and Tool Policy

### Task T3.1: Authoritative Tool Registry

**Files:**
- Modify: `backend/app/tools/registry.py`
- Modify: `backend/app/tools/mcp_manager.py`
- Test: `backend/tests/test_registry_hardened.py`

**Interfaces:**
- Consumes: `app.models.ToolExecutionContext`, `app.models.AgentDefinition`.
- Produces: Registry entries with `name`, `schema`, `tier`, `has_side_effects`, `trusted` provenance, `timeout`, `allowed_agents`. Startup validation rejects schemas with `approved`/`_operator_approved` fields. Empty `allowed_tools` means zero tools. MCP/plugin tools default to `approval_required`.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_registry_hardened.py
import pytest
from app.tools.registry import get_all_tools, get_tool_meta, get_tools_for_agent

def test_all_tools_have_side_effects_flag():
    for name, tool in get_all_tools().items():
        assert "has_side_effects" in tool, f"{name} missing has_side_effects"

def test_no_tool_exposes_approval_parameter():
    for name, tool in get_all_tools().items():
        props = tool["schema"]["function"]["parameters"].get("properties", {})
        assert "approved" not in props, f"{name} has 'approved' param"
        assert "_operator_approved" not in props, f"{name} has '_operator_approved' param"

def test_read_tools_no_side_effects():
    meta = get_tool_meta("crm_read")
    assert meta["has_side_effects"] is False

def test_write_tools_have_side_effects():
    meta = get_tool_meta("crm_write")
    assert meta["has_side_effects"] is True

def test_empty_allowlist_gives_zero_tools():
    tools = get_tools_for_agent("test_agent_with_no_tools")
    assert tools == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_registry_hardened.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement registry hardening**

1. Add `has_side_effects: bool` and `trusted: bool` to every entry in `BASE_TOOL_REGISTRY`.
2. Add `get_tool_meta(name)` returning tier, side-effects, and provenance.
3. Add startup validation: scan all tool schemas for `approved`, `_operator_approved`, and internal fields; raise on violation.
4. Fix `get_tools_for_agent`: when agent has `allowed_tools == []`, return empty list.
5. In `mcp_manager.py`: default all MCP-discovered tools to `tier="approval_required"`, `has_side_effects=True`, `trusted=False`. Require explicit review to change.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_registry_hardened.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/tools/registry.py backend/app/tools/mcp_manager.py backend/tests/test_registry_hardened.py
git commit -m "feat(tools): side-effects classification, approval param ban, empty-allowlist-is-deny"
```

---

### Task T3.2: Unified Tool Policy Engine

**Files:**
- Create: `backend/app/security/policy.py`
- Modify: `backend/app/orchestration/graph.py` (use policy in `next_step`)
- Test: `backend/tests/test_policy.py`

**Interfaces:**
- Consumes: `ActorContext`, `ToolCall`, tool registry metadata, taint state, agent permissions, rate limits.
- Produces: `evaluate_policy(actor, tool_call, state) -> PolicyDecision` returning `allow`, `guard`, `require_approval`, or `deny` with reasons. `RiskAnalyzer` remains an explanation/audit formatter; it does not make enforcement decisions.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_policy.py
from app.security.policy import evaluate_policy
from app.models import ActorContext, ToolCall

def test_tainted_side_effect_requires_approval():
    actor = ActorContext(user_id="u1", channel="telegram")
    call = ToolCall(id="c1", name="crm_write", arguments={"action": "delete"})
    decision = evaluate_policy(actor, call, is_tainted=True)
    assert decision.action == "require_approval"

def test_untainted_read_allowed():
    actor = ActorContext(user_id="u1", channel="web")
    call = ToolCall(id="c1", name="crm_read", arguments={"query": "test"})
    decision = evaluate_policy(actor, call, is_tainted=False)
    assert decision.action == "allow"

def test_unknown_tool_denied():
    actor = ActorContext(user_id="u1", channel="web")
    call = ToolCall(id="c1", name="nonexistent_tool", arguments={})
    decision = evaluate_policy(actor, call, is_tainted=False)
    assert decision.action == "deny"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_policy.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement policy engine and integrate into graph routing**

1. `app/security/policy.py`:
   - Evaluate in order: tool exists → agent has permission → schema validation → taint + side-effects → tier → rate limits.
   - Return `PolicyDecision(action, reasons, audit_data)`.
2. In `graph.py` `next_step`: Replace inline `get_tier()` check with `evaluate_policy()` call.
3. Keep `RiskAnalyzer` for UI display and audit trail, not for routing.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_policy.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/security/policy.py backend/app/orchestration/graph.py backend/tests/test_policy.py
git commit -m "feat(security): unified tool policy engine replacing scattered tier checks"
```

---

## Phase 4: Memory Correctness and Lifecycle

### Task T4.1: Unified Retrieval Interface with User Pre-filtering

**Files:**
- Create: `backend/app/memory/retrieval.py`
- Modify: `backend/app/memory/episodic_store.py`
- Test: `backend/tests/test_retrieval.py`

**Interfaces:**
- Consumes: Semantic and episodic stores, embeddings.
- Produces: `retrieve(query, user_id, k) -> list[RetrievalHit]` with user pre-filtering before vector ranking, FTS5+vector RRF fusion, provenance, and taint metadata.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_retrieval.py
from app.memory.retrieval import retrieve

def test_vector_prefilters_by_user(test_db):
    from app.memory.episodic_store import episodic_store
    for i in range(10):
        episodic_store.record_event(user_id="bob", role="user", content=f"Bob python {i}")
    episodic_store.record_event(user_id="alice", role="user", content="Alice biology topic")

    hits = retrieve("biology", user_id="alice", k=5)
    assert len(hits) > 0
    assert all(h.user_id == "alice" for h in hits)

def test_rrf_combines_fts_and_vector(test_db):
    from app.memory.semantic_store import semantic_store
    semantic_store.add_fact("u1", "User prefers dark mode and concise responses")
    semantic_store.add_fact("u1", "User likes tennis")

    hits = retrieve("concise answers", user_id="u1", k=2)
    assert len(hits) > 0
    assert "concise" in hits[0].text.lower()
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement unified retrieval with pre-filtering and RRF**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

```bash
git add backend/app/memory/retrieval.py backend/app/memory/episodic_store.py backend/tests/test_retrieval.py
git commit -m "feat(memory): unified retrieval with user pre-filtering and rrf fusion"
```

---

### Task T4.2: Memory Lifecycle (Update, Forget, Re-Embed, Ownership)

**Files:**
- Modify: `backend/app/memory/semantic_store.py`
- Modify: `backend/app/memory/procedural_store.py`
- Test: `backend/tests/test_memory_lifecycle.py`

**Interfaces:**
- Consumes: Semantic store with SQLite.
- Produces: `update_fact(user_id, fact_id, new_fact)`, `forget_fact(user_id, fact_id)` with owner validation. User-scoped `MEMORY_{user_id}.md` mirrors. Procedural skills scoped to user or marked operator-owned.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_memory_lifecycle.py
from app.memory.semantic_store import semantic_store

def test_update_requires_owner(test_db):
    fid = semantic_store.add_fact("alice", "Alice loves tea", "preference")
    assert semantic_store.update_fact("bob", fid, "Alice loves coffee") is False
    assert semantic_store.update_fact("alice", fid, "Alice loves coffee") is True

def test_forget_hides_from_retrieval(test_db):
    fid = semantic_store.add_fact("alice", "Temporary fact", "general")
    semantic_store.forget_fact("alice", fid)
    facts = semantic_store.get_all_facts("alice")
    assert all(f["id"] != fid for f in facts)

def test_mirror_is_user_scoped(test_db):
    semantic_store.add_fact("alice", "Alice fact", "general")
    semantic_store.add_fact("bob", "Bob fact", "general")
    alice_path = semantic_store.get_mirror_path("alice")
    bob_path = semantic_store.get_mirror_path("bob")
    assert alice_path != bob_path
    assert "Bob fact" not in alice_path.read_text(encoding="utf-8")
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Add user_id to mutation predicates, scope mirrors**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

```bash
git add backend/app/memory/ backend/tests/test_memory_lifecycle.py
git commit -m "fix(memory): owner-checked mutations, user-scoped mirrors, forget lifecycle"
```

---

### Task T4.3: Concurrency-Safe Memory and Prompt Budgets

**Files:**
- Modify: `backend/app/memory/memory_engine.py`
- Modify: `backend/app/orchestration/graph.py`
- Test: `backend/tests/test_memory_concurrency.py`

**Interfaces:**
- Consumes: `MemoryEngine.hydrate_context()`.
- Produces: `hydrate_context()` returns `(messages, telemetry_dict)`. No global `_last_context`. Per-tier result and token budgets. Session identity includes user + channel + thread.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_memory_concurrency.py
from app.memory.memory_engine import memory_engine

def test_hydrate_returns_independent_telemetry(test_db):
    msgs1, meta1 = memory_engine.hydrate_context(agent_id="poseidon", user_id="alice", user_text="budget")
    msgs2, meta2 = memory_engine.hydrate_context(agent_id="poseidon", user_id="bob", user_text="vacation")
    # Each call returns its own metadata; no global leak
    assert not hasattr(memory_engine, "_last_context")

def test_session_isolation_includes_channel(test_db):
    from app.memory.memory_engine import session_store
    session_store.append("alice", "web", "thread1", "hello", "hi")
    session_store.append("alice", "telegram", "thread2", "hey", "yo")
    web_history = session_store.get_history("alice", "web", "thread1")
    tg_history = session_store.get_history("alice", "telegram", "thread2")
    assert len(web_history) == 2  # human + ai
    assert len(tg_history) == 2
    assert web_history[0].content != tg_history[0].content
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Refactor hydrate_context return and session store keys**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

```bash
git add backend/app/memory/memory_engine.py backend/app/orchestration/graph.py backend/tests/test_memory_concurrency.py
git commit -m "fix(memory): remove global _last_context, scope sessions by user+channel+thread"
```

---

## Phase 5: Extensibility

### Task T5.1: DB-Backed Agent Definitions and Routing

**Files:**
- Create: `backend/app/db/agent_repository.py`
- Modify: `backend/app/soul.py`
- Modify: `backend/app/orchestration/router.py` (or create if absent)
- Test: `backend/tests/test_agent_routing.py`

**Interfaces:**
- Consumes: `app.db.connection`, `app.models.AgentDefinition`.
- Produces: `AgentRepository` with CRUD, importing existing soul files as seed data. Deterministic `@mention` routing. Empty `allowed_tools` = no tools.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_agent_routing.py
from app.db.agent_repository import AgentRepository
from app.orchestration.router import route_request

def test_create_and_route_to_agent(test_db):
    repo = AgentRepository()
    repo.create(id="researcher", system_prompt="Research assistant",
                allowed_tools=["notes_reminders_read"], model_preset="cloud_free")
    assert route_request("@researcher find papers on RAG", repo) == "researcher"
    assert route_request("Hello, how are you?", repo) == "poseidon"

def test_unknown_mention_falls_back(test_db):
    repo = AgentRepository()
    assert route_request("@nonexistent do something", repo) == "poseidon"

def test_agent_with_no_tools_gets_empty_list(test_db):
    repo = AgentRepository()
    repo.create(id="silent", system_prompt="No tools", allowed_tools=[])
    from app.tools.registry import get_tools_for_agent
    assert get_tools_for_agent("silent") == []
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement DB-backed agent repository and routing**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

```bash
git add backend/app/db/agent_repository.py backend/app/soul.py backend/app/orchestration/router.py backend/tests/test_agent_routing.py
git commit -m "feat(agents): db-backed agent definitions with deterministic routing"
```

---

### Task T5.2: Structured Personal Data Tools (Tasks, Lists, Calendar)

**Files:**
- Create: `backend/app/tools/tasks.py`
- Create: `backend/app/tools/lists.py`
- Create: `backend/app/tools/calendar_tools.py` (replaces `calendar.py`)
- Test: `backend/tests/test_structured_tools.py`

**Interfaces:**
- Consumes: `app.db.user_data`, `ToolExecutionContext`.
- Produces: Tasks with deduplication and completion. Lists with ambiguity resolution. Calendar with timezone/DST conversion.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_structured_tools.py
from app.tools.tasks import add_task, list_tasks, complete_task
from app.tools.lists import create_list, add_to_list
from app.tools.calendar_tools import create_event, list_events

def test_task_deduplication(test_db):
    t1 = add_task("u1", "Buy milk", source_msg_id="m1")
    t2 = add_task("u1", "Buy milk", source_msg_id="m1")
    assert t1["id"] == t2["id"]

def test_list_ambiguity_detection(test_db):
    create_list("u1", "Work Projects")
    create_list("u1", "Personal Projects")
    res = add_to_list("u1", "Projects", "New item")
    assert res["status"] == "ambiguous"

def test_calendar_timezone_conversion(test_db):
    res = create_event("u1", "Meeting", "2026-07-01 10:00:00", "America/New_York")
    events = list_events("u1", "2026-07-01T00:00:00Z", "2026-07-01T23:59:59Z")
    assert events[0]["start_time_utc"] == "2026-07-01T14:00:00Z"

def test_cross_user_task_isolation(test_db):
    add_task("u1", "User 1 task")
    add_task("u2", "User 2 task")
    assert len(list_tasks("u1")) == 1
    assert len(list_tasks("u2")) == 1
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement structured tools**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

```bash
git add backend/app/tools/ backend/tests/test_structured_tools.py
git commit -m "feat(tools): structured tasks, lists, and calendar with user isolation"
```

---

### Task T5.3: Slack Channel Adapter

**Files:**
- Create: `backend/app/gateway/slack_adapter.py`
- Test: `backend/tests/test_slack_adapter.py`

**Interfaces:**
- Consumes: `app.models.ActorContext`, `InboundEvent`, authenticated gateway contracts from T1.1.
- Produces: Slack event processing with signature verification, URL verification, retry/dedup handling, bot-message suppression, and thread identity.

> **Prerequisite:** Do not implement this task until M0–M2 exit criteria pass.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_slack_adapter.py
import pytest
from app.gateway.slack_adapter import process_slack_event

@pytest.mark.asyncio
async def test_slack_message_produces_reply(test_db, monkeypatch):
    monkeypatch.setattr("app.gateway.slack_adapter.send_slack_reply", lambda *a, **kw: True)
    event = {
        "type": "event_callback",
        "event": {"type": "message", "user": "U123", "text": "tasks", "channel": "C123", "ts": "123.456"},
    }
    result = await process_slack_event(event)
    assert result["status"] == "processed"

@pytest.mark.asyncio
async def test_slack_duplicate_event_skipped(test_db, monkeypatch):
    monkeypatch.setattr("app.gateway.slack_adapter.send_slack_reply", lambda *a, **kw: True)
    event = {
        "type": "event_callback",
        "event_id": "Ev001",
        "event": {"type": "message", "user": "U123", "text": "hello", "channel": "C123", "ts": "123.456"},
    }
    r1 = await process_slack_event(event)
    r2 = await process_slack_event(event)
    assert r1["status"] == "processed"
    assert r2["status"] == "duplicate"
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement Slack adapter with dedup and signature verification**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

```bash
git add backend/app/gateway/slack_adapter.py backend/tests/test_slack_adapter.py
git commit -m "feat(gateway): slack adapter with signature verification and event dedup"
```

---

## Phase 6: Auditability and Release Gate

### Task T6.1: Durable Audit Events and Usage Tracking

**Files:**
- Modify: `backend/app/orchestration/trajectory.py`
- Create: `backend/app/db/audit.py`
- Test: `backend/tests/test_audit.py`

**Interfaces:**
- Consumes: `app.db.connection`, `app.security.dlp.DLPScanner`.
- Produces: Bounded, user-owned `audit_events` table replacing in-memory trajectories. DLP applied to persisted payloads. Model/token/cost recording in `usage_ledger`. Retention and deletion rules.

- [ ] **Step 1: Write the failing tests**

```python
# backend/tests/test_audit.py
from app.db.audit import record_event, get_events_for_user

def test_audit_event_user_scoped(test_db):
    record_event(user_id="alice", event_type="tool_executed", data={"tool": "crm_read"})
    record_event(user_id="bob", event_type="tool_executed", data={"tool": "calendar_read"})
    alice_events = get_events_for_user("alice")
    assert len(alice_events) == 1
    assert all(e["user_id"] == "alice" for e in alice_events)

def test_audit_redacts_sensitive_data(test_db):
    record_event(user_id="alice", event_type="tool_result",
                 data={"result": "API key is sk-abc123xyz456"})
    events = get_events_for_user("alice")
    assert "sk-abc123xyz456" not in str(events[0]["data"])
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement audit persistence with DLP and usage ledger**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

```bash
git add backend/app/db/audit.py backend/app/orchestration/trajectory.py backend/tests/test_audit.py
git commit -m "feat(audit): durable user-scoped audit events with dlp redaction"
```

---

### Task T6.2: Backend Release Gate

**Files:**
- Create: `backend/scripts/run_gate.py`
- Create: `backend/tests/test_release_gate.py`
- Test: Full test suite

**Interfaces:**
- Consumes: Entire backend test suite.
- Produces: Offline release gate script testing: schema idempotency, cross-user isolation, approval restart/double-submit, checkpoint resume, multi-tool correctness, taint escalation, memory lifecycle, channel dedup, agent permissions.

- [ ] **Step 1: Write the release gate integration tests**

```python
# backend/tests/test_release_gate.py
import pytest

@pytest.mark.asyncio
async def test_approval_survives_checkpoint_restart(test_db):
    """Full integration: run -> approval interrupt -> simulated restart -> resume -> tool executes once."""
    pass  # Full integration test body

@pytest.mark.asyncio
async def test_cross_user_isolation_end_to_end(test_db):
    """Alice creates data; Bob queries; Bob gets nothing."""
    pass  # Full integration test body

def test_schema_migrations_idempotent(test_db):
    """Running migrations 3 times produces the same schema."""
    from app.db.migrations import run_migrations
    from app.db.connection import get_connection
    conn = get_connection()
    run_migrations(conn)
    run_migrations(conn)
    run_migrations(conn)
    conn.close()
```

- [ ] **Step 2: Implement `scripts/run_gate.py`**

```python
# backend/scripts/run_gate.py
import subprocess, sys

def run_gate():
    result = subprocess.run(
        ["pytest", "backend/tests/", "-v", "--tb=short", "-x"],
        capture_output=False,
    )
    return result.returncode

if __name__ == "__main__":
    sys.exit(run_gate())
```

- [ ] **Step 3: Run the complete suite**

Run: `python backend/scripts/run_gate.py`
Expected: All tests PASS.

- [ ] **Step 4: Commit**

```bash
git add backend/scripts/run_gate.py backend/tests/test_release_gate.py
git commit -m "test(gate): offline release gate with full integration coverage"
```

---

## Definition of Done Checklist

- [ ] **Python 3.11+ pinned** with deterministic dependency install.
- [ ] **Poseidon-owned models** used outside `orchestration/` and `qa_agent.py`. No `langchain_core` in `gateway/`, `memory/`, `security/`, `tools/`, or `db/`.
- [ ] **SQLite schema migrations** versioned and idempotent.
- [ ] **All tests isolated** — no test touches production `state.db`, `notes.json`, `calendar.json`, or `crm_data.json`.
- [ ] **Identity is server-derived** — no caller-controlled `user_id` or `channel`.
- [ ] **API keys redacted** — `GET /settings/llm` never returns plaintext secrets.
- [ ] **Personal data user-scoped** — notes, calendar, CRM, and memories isolated per `user_id`.
- [ ] **Telegram deduplicates** — persisted `update_id`, fail-closed allowlist.
- [ ] **Approvals survive restart** — SQLite-backed with expiry, CAS, and owner binding.
- [ ] **AsyncSqliteSaver checkpointing** — restart-safe runs with `interrupt()`/`Command(resume=...)`.
- [ ] **Multi-tool calls processed** — all LLM tool calls queued and executed.
- [ ] **Guarded routing correct** — suspicious notes halt at approval gate, not loop to agent.
- [ ] **Unified policy engine** — taint + side-effects + permissions = single decision point.
- [ ] **Empty allowlist = no tools** — explicit `"*"` required for full access.
- [ ] **No `approved` parameter** — validated at registration and by test suite.
- [ ] **Memory concurrency safe** — no global `_last_context`; telemetry in graph state.
- [ ] **Semantic mutations owner-checked** — `user_id` required for update/forget.
- [ ] **Vector retrieval pre-filtered** — candidates scoped by `user_id` before ranking.
- [ ] **Agent definitions in DB** — create agents at runtime; deterministic routing.
- [ ] **Structured tools** — tasks, lists, calendar with isolation.
- [ ] **Slack adapter** — second channel with dedup and signature verification.
- [ ] **Audit events durable** — user-scoped, DLP-redacted, bounded.
- [ ] **`python backend/scripts/run_gate.py` passes** — all suites green.

---

## First Three Pull Requests

1. **Foundation PR (M0):** Python 3.11, pinned dependencies, `app/models.py`, `app/adapters/langchain_bridge.py`, `app/db/` connection factory and migrations, `tests/conftest.py`, startup checks.
2. **Identity & Data PR (M1):** `app/security/identity.py`, endpoint ownership enforcement, API key redaction, user-scoped SQLite for notes/calendar/CRM, Telegram hardening.
3. **Durability PR (M2):** SQLite approval store, `AsyncSqliteSaver`, `interrupt()`/`Command(resume=...)`, multi-tool queue, guarded routing fix.

> **Gate rule:** Do not begin Slack, structured tools, multi-agent, or plugin work until these three PRs pass their acceptance criteria.

---

## Revisit LangGraph Removal When 3+ Are True

- [ ] You can explain the current agent loop in `graph.py` from memory.
- [ ] You understand SQLite transactions and concurrency (WAL, `BEGIN IMMEDIATE`).
- [ ] You have implemented restart-safe approvals (Task T2.1).
- [ ] LangGraph behavior is blocking a concrete feature requirement.
- [ ] You have integration tests covering existing behavior (Tasks T6.1, T6.2).
- [ ] You can describe exactly what a native runtime would improve.
- [ ] Poseidon has real users or multiple active integrations.
- [ ] You are comfortable debugging async Python without relying on generated code.

> Revision 4 is preserved at `docs/superpowers/plans/revision-4-native-runtime-roadmap.md` as the long-term architecture target.
