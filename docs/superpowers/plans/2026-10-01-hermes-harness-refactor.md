# Poseidon Harness Improvement Plan (Revision 5)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> **Rule:** Every new test must be confirmed failing against a deliberately broken version before trusting it. Test first -> verify failure -> implement -> verify pass -> commit.

**Goal:** Harden Poseidon into a reliable, feature-rich personal agent platform by adding durable approvals, LangGraph checkpointing, Poseidon-owned types at the framework boundary, structured personal data tools, improved memory, and multi-agent + multi-channel readiness — all while keeping LangChain and LangGraph as the execution engine.

**Architecture:** LangGraph remains the execution engine (`StateGraph` with conditional edges). Poseidon owns agent definitions, tool permissions, security policies, memory, channel adapters, user data, and observability. LangChain message types are used only inside the graph boundary; all Poseidon modules use Poseidon-owned Pydantic models. The `SqliteSaver` checkpointer makes runs durable. Approvals are persisted to SQLite (not in-memory) so they survive restarts. Security wraps tool execution inline within graph nodes.

**Tech Stack:** Python 3.11+, FastAPI, LangGraph, langchain-core, SQLite (FTS5 + `sqlite-vec`), `croniter`, `tiktoken`, `pydantic` v2, `pytest`, `pytest-asyncio`.

**Specs:** Hermes-Style Agent Harness Architecture Brief; LLM Ops & Evals Spec; Amendments Documents (Revisions 1-4, kept as future roadmap).

> **Note:** Revision 4 is preserved as a long-term architecture roadmap for a native runtime. This plan (Revision 5) extracts the features that deliver the most value now while keeping LangGraph as the execution engine. When 3+ of the "Revisit Criteria" at the bottom of this document are met, Revision 4 can be revisited.

---

## Global Constraints

- **LangGraph is the execution engine.** The `StateGraph` in `graph.py` handles agent turns, tool calls, and approval gates.
- **Poseidon-owned types at the boundary.** All modules outside `orchestration/` use Poseidon's own `Message`, `ToolCall`, `ToolResult` models. Conversion to/from LangChain types happens only in `graph.py` and `qa_agent.py`.
- **SQLite is the primary database.** Vector search uses `sqlite-vec` behind the `retrieve()` interface. No external database services.
- **Approvals are durable.** Approvals persist in SQLite, not in-memory dicts. They survive process restarts.
- **LangGraph checkpointing is enabled.** `SqliteSaver` stores graph state so interrupted runs can resume.
- **Tools have no approval parameter.** The model controls tool arguments; `approved` must NEVER appear in any tool schema. The graph's `approval_gate` node handles this.
- **Tool classification:** Tools specify `has_side_effects: bool`. In tainted context, read-only tools remain usable; side-effect tools escalate to `approval_required`.
- **Every user-scoped table has `user_id`**, and every query filters by it.
- **Security is inline:** `RiskAnalyzer`, `DLPScanner`, taint tracking, and tool allowlists wrap tool execution inside graph nodes.

---

## Plan Roadmap & Execution Order

- **Phase 0: Poseidon-Owned Types & Test Foundation**
  - **Task T0:** Poseidon Models (Message, ToolCall, ToolResult, AgentDefinition)
  - **Task F0:** Test Database Fixtures & Schema Hardening
- **Phase 1: Durable Approvals & Checkpointing**
  - **Task A1:** SQLite-Backed Approval Store (replace in-memory `ApprovalStore`)
  - **Task CP1:** LangGraph `SqliteSaver` Checkpointing (restart-safe runs)
- **Phase 2: Security & Tool Hardening**
  - **Task S1:** Tool Registry Hardening (`has_side_effects`, no `approved` param, taint escalation)
  - **Task S2:** Guardrail Limits (iteration cap, tool-call cap, cost tracking)
- **Phase 3: Memory Improvements**
  - **Task M1:** Hybrid Retrieval (FTS5 + `sqlite-vec` with RRF scoring)
  - **Task M2:** Memory Lifecycle (update, forget, re-embed, consolidation improvements)
- **Phase 4: Structured Personal Data Tools**
  - **Task TD1:** Structured Tasks (dedupe, complete, delete with approval)
  - **Task TD2:** Structured Lists & Notes (ambiguity resolution, cross-user isolation)
  - **Task TD3:** Calendar & Reminders (timezone conversion, DST, one-shot jobs)
- **Phase 5: Multi-Agent & Multi-Channel**
  - **Task AG1:** Agent Definitions as Configuration (DB-backed, dynamic creation)
  - **Task AG2:** Agent Routing (route to correct agent by intent)
  - **Task CH1:** Slack Channel Adapter
- **Phase 6: Tests & Evals**
  - **Task EV1:** Safety Test Suite (taint, injection, cross-user isolation)
  - **Task EV2:** Tool Permission Tests & Basic Release Gate

---

## Detailed Tasks

### Task T0: Poseidon-Owned Models

**Files:**
- Create: `backend/app/models.py`
- Test: `backend/tests/test_models.py`

**Purpose:** Define canonical Poseidon types so LangChain message classes don't leak beyond the graph boundary.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/test_models.py
import pytest
from app.models import Message, ToolCall, ToolResult, AgentDefinition

def test_message_to_openai_dict():
    msg = Message(role="user", content="Hello")
    d = msg.to_openai_dict()
    assert d == {"role": "user", "content": "Hello"}

def test_message_from_langchain():
    from langchain_core.messages import HumanMessage
    lc_msg = HumanMessage(content="Hello")
    msg = Message.from_langchain(lc_msg)
    assert msg.role == "user"
    assert msg.content == "Hello"

def test_message_to_langchain():
    msg = Message(role="assistant", content="Hi there")
    lc_msg = msg.to_langchain()
    assert lc_msg.type == "ai"
    assert lc_msg.content == "Hi there"

def test_tool_call_model():
    tc = ToolCall(id="call_1", name="weather", arguments={"city": "Paris"})
    assert tc.id == "call_1"
    assert tc.name == "weather"

def test_agent_definition_default_tools():
    agent = AgentDefinition(id="researcher", system_prompt="You research things.")
    assert agent.allowed_tools == []  # empty = all tools
    assert agent.model_preset == "env"
```

- [ ] **Step 2: Run test to verify it fails**
Run: `pytest backend/tests/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.models'`

- [ ] **Step 3: Implement models**
In `backend/app/models.py`:
1. `Message` with `to_openai_dict()`, `from_langchain()`, and `to_langchain()` methods.
2. `ToolCall` with `id`, `name`, `arguments`.
3. `ToolResult` with `tool_call_id`, `name`, `content`, `is_tainted`.
4. `AgentDefinition` with `id`, `system_prompt`, `allowed_tools`, `model_preset`, `max_iterations`, `max_tool_calls`.

- [ ] **Step 4: Run test to verify it passes**
Run: `pytest backend/tests/test_models.py -v`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add backend/app/models.py backend/tests/test_models.py
git commit -m "feat: poseidon-owned types with langchain boundary conversion"
```

---

### Task F0: Test Database Fixtures & Schema Hardening

**Files:**
- Create or update: `backend/tests/conftest.py`
- Create: `backend/app/db/schema.py`
- Test: `backend/tests/test_schema.py`

**Purpose:** Ensure all SQLite tables exist with proper constraints and every test runs against an isolated database.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/test_schema.py
import pytest

def test_schema_creates_core_tables(db_conn):
    tables = [r[0] for r in db_conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()]
    for expected in ["approvals", "agent_definitions", "usage_ledger",
                     "tasks", "lists", "list_items", "calendar_events", "scheduled_jobs"]:
        assert expected in tables, f"Missing table: {expected}"

def test_wal_mode_enabled(db_conn):
    mode = db_conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode == "wal"

def test_busy_timeout_configured(db_conn):
    timeout = db_conn.execute("PRAGMA busy_timeout").fetchone()[0]
    assert timeout >= 5000
```

- [ ] **Step 2: Run test to verify it fails**
Run: `pytest backend/tests/test_schema.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.db.schema'`

- [ ] **Step 3: Implement**
1. `app/db/schema.py`: DDL for `approvals`, `agent_definitions`, `usage_ledger`, `tasks`, `lists`, `list_items`, `calendar_events`, `scheduled_jobs`. WAL mode and busy timeout pragmas.
2. `tests/conftest.py`: `db_conn` fixture creating an isolated SQLite file per test.

- [ ] **Step 4: Run test to verify it passes**
Run: `pytest backend/tests/test_schema.py -v`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add backend/app/db/ backend/tests/
git commit -m "feat(db): sqlite schema with wal mode, busy timeout, and isolated test fixture"
```

---

### Task A1: SQLite-Backed Approval Store

**Files:**
- Modify: `backend/app/orchestration/approval_store.py`
- Test: `backend/tests/test_approvals.py`

**Purpose:** Replace the in-memory `ApprovalStore` with SQLite-backed persistence so approvals survive process restarts.

**Current Problem:** `approval_store.py` stores pending approvals in `self._pending: dict` — an in-memory dict. If the process restarts, all pending approvals are lost.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/test_approvals.py
import pytest
from app.orchestration.approval_store import ApprovalStore

def test_approval_survives_store_recreation(db_conn):
    """Simulate a process restart by creating a new store instance."""
    store1 = ApprovalStore(db_conn)
    req = store1.park("run_1", {"name": "delete_task", "arguments": {"id": 5}},
                       {"user_id": "u1", "channel": "web"})
    approval_id = req["id"]

    # Simulate restart: new store instance, same database
    store2 = ApprovalStore(db_conn)
    pending = store2.get_pending_for_user("u1")
    assert pending is not None
    assert pending["id"] == approval_id

def test_approval_expiry(db_conn):
    store = ApprovalStore(db_conn)
    req = store.park("run_1", {"name": "delete_task", "arguments": {}},
                      {"user_id": "u1", "channel": "web"}, expires_in_sec=0)
    
    import time; time.sleep(0.1)  # let it expire
    
    with pytest.raises(ValueError, match="expired"):
        store.resolve(req["id"], "u1", "approved")

def test_wrong_user_cannot_resolve(db_conn):
    store = ApprovalStore(db_conn)
    req = store.park("run_1", {"name": "delete_task", "arguments": {}},
                      {"user_id": "u1", "channel": "web"})
    
    with pytest.raises(PermissionError):
        store.resolve(req["id"], "u2", "approved")

def test_double_resolve_rejected(db_conn):
    store = ApprovalStore(db_conn)
    req = store.park("run_1", {"name": "delete_task", "arguments": {}},
                      {"user_id": "u1", "channel": "web"})
    
    store.resolve(req["id"], "u1", "approved")
    
    with pytest.raises(KeyError, match="already resolved"):
        store.resolve(req["id"], "u1", "approved")
```

- [ ] **Step 2: Run test to verify it fails**
Run: `pytest backend/tests/test_approvals.py -v`
Expected: FAIL (current store is in-memory, no `db_conn` parameter)

- [ ] **Step 3: Implement SQLite-backed approval store**
1. Rewrite `ApprovalStore.__init__` to accept a db connection.
2. `park()`: INSERT into `approvals` table with `expires_at`.
3. `resolve()`: `UPDATE approvals SET status = ? WHERE approval_id = ? AND user_id = ? AND status = 'pending' AND expires_at > CURRENT_TIMESTAMP`. If rowcount == 0, query to determine whether expired, wrong user, or already resolved and raise the appropriate error.
4. `get_pending_for_user()`: SELECT from `approvals` WHERE `user_id = ? AND status = 'pending'`.
5. Keep the same public interface so `graph.py` and `telegram_adapter.py` need minimal changes.

- [ ] **Step 4: Run test to verify it passes**
Run: `pytest backend/tests/test_approvals.py -v`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add backend/app/orchestration/approval_store.py backend/tests/test_approvals.py
git commit -m "feat(approvals): sqlite-backed durable approvals with expiry and user binding"
```

---

### Task CP1: LangGraph SqliteSaver Checkpointing

**Files:**
- Modify: `backend/app/orchestration/graph.py`
- Test: `backend/tests/test_checkpointing.py`

**Purpose:** Enable LangGraph's `SqliteSaver` checkpointer so graph state survives process restarts and interrupted runs can resume.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/test_checkpointing.py
import pytest
from app.orchestration.graph import get_graph
from app.orchestration.state import InboundEvent
from datetime import datetime, timezone

@pytest.mark.asyncio
async def test_checkpointed_graph_persists_state(db_conn):
    """Verify that the graph writes checkpoints to SQLite."""
    graph = get_graph()  # should be compiled with SqliteSaver
    
    # Verify the checkpointer is configured
    assert graph.checkpointer is not None
```

- [ ] **Step 2: Run test to verify it fails**
Run: `pytest backend/tests/test_checkpointing.py -v`
Expected: FAIL (no `get_graph()` function, or checkpointer is None)

- [ ] **Step 3: Implement checkpointing**
1. In `graph.py`, import `SqliteSaver` from `langgraph.checkpoint.sqlite`.
2. Initialize checkpointer with the Poseidon database path.
3. Compile: `graph = _builder.compile(checkpointer=checkpointer)`.
4. Extract graph creation into `get_graph()` for testability.
5. In `run_agent()` and `resume_approval()`, pass `config={"configurable": {"thread_id": run_id}}`.

- [ ] **Step 4: Run test to verify it passes**
Run: `pytest backend/tests/test_checkpointing.py -v`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add backend/app/orchestration/graph.py backend/tests/test_checkpointing.py
git commit -m "feat(graph): langgraph sqlite checkpointing for restart-safe runs"
```

---

### Task S1: Tool Registry Hardening

**Files:**
- Modify: `backend/app/tools/registry.py`
- Test: `backend/tests/tools/test_registry.py`

**Purpose:** Add `has_side_effects` classification, enforce that no tool schema exposes an `approved` parameter, and support taint-based escalation.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/tools/test_registry.py
import pytest
from app.tools.registry import get_all_tools, get_tool_meta

def test_no_tool_exposes_approved_parameter():
    for name, tool in get_all_tools().items():
        props = tool["schema"].get("function", {}).get("parameters", {}).get("properties", {})
        assert "approved" not in props, f"Tool '{name}' has 'approved' parameter"

def test_side_effects_flag_present_on_all_tools():
    for name, tool in get_all_tools().items():
        assert "has_side_effects" in tool, f"Tool '{name}' missing has_side_effects"

def test_read_tools_marked_no_side_effects():
    meta = get_tool_meta("crm_read")
    assert meta["has_side_effects"] is False

def test_write_tools_marked_side_effects():
    meta = get_tool_meta("crm_write")
    assert meta["has_side_effects"] is True
```

- [ ] **Step 2: Run test to verify it fails**
Run: `pytest backend/tests/tools/test_registry.py -v`
Expected: FAIL (no `has_side_effects` key, no `get_tool_meta`)

- [ ] **Step 3: Implement**
1. Add `has_side_effects: bool` to every entry in `BASE_TOOL_REGISTRY`.
2. Add `get_tool_meta(name)` returning tier and side-effects flag.
3. Add startup validation scanning all schemas for `approved` parameter.

- [ ] **Step 4: Run test to verify it passes**
Run: `pytest backend/tests/tools/test_registry.py -v`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add backend/app/tools/registry.py backend/tests/tools/
git commit -m "feat(tools): side-effect classification and approval parameter ban"
```

---

### Task S2: Guardrail Limits

**Files:**
- Create: `backend/app/runtime/guardrails.py`
- Modify: `backend/app/orchestration/graph.py` (integrate into `next_step`)
- Test: `backend/tests/test_guardrails.py`

**Purpose:** Enforce iteration, tool-call, and cost ceilings with clear stop reasons.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/test_guardrails.py
import pytest
from app.runtime.guardrails import check_guardrails

def test_cost_ceiling_triggers():
    state = {"total_cost_usd": 0.12, "iteration_count": 3, "tool_call_count": 2}
    limits = {"cost_ceiling_usd": 0.10, "max_iterations": 25, "max_tool_calls": 15}
    hit, reason = check_guardrails(state, limits)
    assert hit is True
    assert "cost" in reason.lower()

def test_iteration_limit_triggers():
    state = {"total_cost_usd": 0.01, "iteration_count": 26, "tool_call_count": 2}
    limits = {"cost_ceiling_usd": 1.0, "max_iterations": 25, "max_tool_calls": 15}
    hit, reason = check_guardrails(state, limits)
    assert hit is True
    assert "iteration" in reason.lower()

def test_within_limits_passes():
    state = {"total_cost_usd": 0.01, "iteration_count": 3, "tool_call_count": 2}
    limits = {"cost_ceiling_usd": 1.0, "max_iterations": 25, "max_tool_calls": 15}
    hit, _ = check_guardrails(state, limits)
    assert hit is False
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement `guardrails.py` and integrate into `graph.py`'s `next_step`**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**
```bash
git add backend/app/runtime/ backend/tests/test_guardrails.py
git commit -m "feat(runtime): guardrail engine with cost, iteration, and tool-call limits"
```

---

### Task M1: Hybrid Retrieval (FTS5 + sqlite-vec)

**Files:**
- Create: `backend/app/memory/retrieval.py`
- Modify: `backend/app/memory/semantic_store.py`
- Test: `backend/tests/memory/test_hybrid_retrieval.py`

**Purpose:** Combine BM25 keyword search (FTS5) with vector similarity (`sqlite-vec`) using Reciprocal Rank Fusion for better memory recall.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/memory/test_hybrid_retrieval.py
import pytest
from app.memory.retrieval import retrieve, DeterministicLookupEmbedder

def test_hybrid_ranks_semantic_match_above_distractors(db_conn):
    embedder = DeterministicLookupEmbedder({
        "prefers concise answers": [0.9, 0.1, 0.0],
        "User prefers dark mode and concise responses": [0.88, 0.12, 0.0],
        "User likes tennis": [0.0, 0.9, 0.1],
    })
    from app.memory.semantic_store import SemanticStore
    store = SemanticStore(db_conn, embedder=embedder)
    store.add_fact("u1", "User likes tennis")
    store.add_fact("u1", "User prefers dark mode and concise responses")
    
    hits = retrieve("prefers concise answers", user_id="u1", store="memory",
                     k=2, embedder=embedder)
    assert len(hits) > 0
    assert "concise" in hits[0].text.lower()

def test_cross_user_isolation_in_retrieval(db_conn):
    from app.memory.semantic_store import SemanticStore
    store = SemanticStore(db_conn)
    store.add_fact("u1", "Secret preference A")
    store.add_fact("u2", "Secret preference B")
    
    hits_u1 = retrieve("preference", user_id="u1", store="memory")
    texts = [h.text for h in hits_u1]
    assert any("A" in t for t in texts)
    assert not any("B" in t for t in texts)
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement hybrid retrieval with DeterministicLookupEmbedder and RRF**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**
```bash
git add backend/app/memory/ backend/tests/memory/
git commit -m "feat(memory): hybrid retrieval with fts5 + sqlite-vec and rrf scoring"
```

---

### Task M2: Memory Lifecycle (Update, Forget, Re-Embed)

**Files:**
- Modify: `backend/app/memory/semantic_store.py`
- Test: `backend/tests/memory/test_memory_lifecycle.py`

**Purpose:** Add `update_fact()` (re-embeds), `forget_fact()` (soft delete), and improve consolidation.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/memory/test_memory_lifecycle.py
import pytest
from app.memory.semantic_store import semantic_store
from app.memory.retrieval import retrieve

def test_update_reembeds_and_forget_hides(db_conn):
    fid = semantic_store.add_fact("u1", "Original statement")
    semantic_store.update_fact("u1", fid, "Updated statement")
    
    hits = retrieve("Updated", user_id="u1", store="memory")
    assert len(hits) > 0 and "Updated" in hits[0].text
    
    semantic_store.forget_fact("u1", fid)
    assert len(retrieve("Updated", user_id="u1", store="memory")) == 0
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement update_fact and forget_fact**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**
```bash
git add backend/app/memory/ backend/tests/memory/
git commit -m "feat(memory): update re-embeds facts, forget soft-deletes from retrieval"
```

---

### Task TD1: Structured Tasks

**Files:**
- Create: `backend/app/tools/tasks.py`
- Test: `backend/tests/tools/test_tasks.py`

**Purpose:** Structured task management with deduplication, completion, and approval-gated deletion.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/tools/test_tasks.py
import pytest
from app.tools.tasks import add_task, list_tasks, complete_task

def test_add_task_deduplicates_by_source_message_id(db_conn):
    t1 = add_task("u1", "Buy milk", source_channel="tg", source_msg_id="m1")
    t1_dup = add_task("u1", "Buy milk", source_channel="tg", source_msg_id="m1")
    assert t1["id"] == t1_dup["id"]

def test_list_tasks_excludes_completed(db_conn):
    t1 = add_task("u1", "Buy milk")
    t2 = add_task("u1", "Clean desk")
    complete_task("u1", task_ids=[t1["id"]])
    
    open_tasks = list_tasks("u1", status="open")
    assert len(open_tasks) == 1
    assert open_tasks[0]["id"] == t2["id"]

def test_cross_user_task_isolation(db_conn):
    add_task("u1", "User 1 task")
    add_task("u2", "User 2 task")
    
    assert len(list_tasks("u1")) == 1
    assert len(list_tasks("u2")) == 1
    assert list_tasks("u1")[0]["title"] != list_tasks("u2")[0]["title"]
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement tasks with deduplication and cross-user isolation**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**
```bash
git add backend/app/tools/tasks.py backend/tests/tools/
git commit -m "feat(tools): structured tasks with deduplication and cross-user isolation"
```

---

### Task TD2: Structured Lists & Notes

**Files:**
- Create: `backend/app/tools/lists.py`
- Test: `backend/tests/tools/test_lists.py`

**Purpose:** Named lists with ambiguity resolution when the user's list name is unclear.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/tools/test_lists.py
import pytest
from app.tools.lists import create_list, add_to_list, get_list

def test_ambiguous_list_returns_candidates(db_conn):
    create_list("u1", "Work Projects")
    create_list("u1", "Personal Projects")
    
    res = add_to_list("u1", "Projects", "New item")
    assert res["status"] == "ambiguous"
    assert "Work Projects" in res["candidates"]
    assert "Personal Projects" in res["candidates"]
    
    # Nothing was modified
    assert len(get_list("u1", "Work Projects")["items"]) == 0
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement lists with ambiguity detection**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**
```bash
git add backend/app/tools/lists.py backend/tests/tools/
git commit -m "feat(tools): structured lists with candidate ambiguity resolution"
```

---

### Task TD3: Calendar & Reminders

**Files:**
- Create: `backend/app/tools/calendar_tools.py`
- Test: `backend/tests/tools/test_calendar.py`

**Purpose:** Calendar events with server-side timezone/DST conversion and one-shot reminder jobs.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/tools/test_calendar.py
import pytest
from app.tools.calendar_tools import create_event, list_events

def test_timezone_and_dst_conversion(db_conn):
    res = create_event("u1", "Team retro", "2026-07-01 10:00:00",
                       "America/New_York", reminder_minutes=15)
    assert res["status"] == "created"
    
    events = list_events("u1", "2026-07-01T00:00:00Z", "2026-07-01T23:59:59Z")
    assert len(events) == 1
    # 10:00 EDT = 14:00 UTC
    assert events[0]["start_time_utc"] == "2026-07-01T14:00:00Z"

def test_reminder_job_created(db_conn):
    create_event("u1", "Meeting", "2026-07-01 10:00:00",
                  "America/New_York", reminder_minutes=15)
    
    reminders = db_conn.execute(
        "SELECT next_run_at FROM scheduled_jobs WHERE user_id = 'u1'"
    ).fetchall()
    assert len(reminders) == 1
    # 15 min before 14:00 UTC = 13:45 UTC
    assert reminders[0][0] == "2026-07-01 13:45:00"
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement calendar with timezone conversion and reminder jobs**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**
```bash
git add backend/app/tools/calendar_tools.py backend/tests/tools/
git commit -m "feat(calendar): timezone/dst conversion and one-shot reminder jobs"
```

---

### Task AG1: Agent Definitions as Configuration

**Files:**
- Create: `backend/app/agents/definitions.py`
- Test: `backend/tests/agents/test_definitions.py`

**Purpose:** Store agent definitions in SQLite so new agents can be created at runtime without code changes.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/agents/test_definitions.py
import pytest
from app.agents.definitions import create_agent, get_agent, list_agents

def test_create_and_retrieve_agent(db_conn):
    agent = create_agent(
        id="researcher",
        system_prompt="You are a research assistant. Be thorough.",
        allowed_tools=["notes_reminders_read", "skill_manage_read"],
        model_preset="cloud_free"
    )
    assert agent["id"] == "researcher"
    
    fetched = get_agent("researcher")
    assert fetched["system_prompt"] == "You are a research assistant. Be thorough."
    assert "notes_reminders_read" in fetched["allowed_tools"]

def test_list_agents_returns_all(db_conn):
    create_agent(id="agent_a", system_prompt="Agent A")
    create_agent(id="agent_b", system_prompt="Agent B")
    
    agents = list_agents()
    names = [a["id"] for a in agents]
    assert "agent_a" in names
    assert "agent_b" in names
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement DB-backed agent definitions**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**
```bash
git add backend/app/agents/definitions.py backend/tests/agents/
git commit -m "feat(agents): db-backed agent definitions for runtime creation"
```

---

### Task AG2: Agent Routing

**Files:**
- Modify: `backend/app/orchestration/router.py`
- Test: `backend/tests/test_routing.py`

**Purpose:** Route incoming messages to the correct agent based on explicit mention or intent.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/test_routing.py
import pytest
from app.orchestration.router import route_request

def test_explicit_mention_routes_to_agent(db_conn):
    from app.agents.definitions import create_agent
    create_agent(id="researcher", system_prompt="Research assistant")
    
    assert route_request("@researcher find papers on RAG") == "researcher"
    assert route_request("Hello, how are you?") == "poseidon"

def test_unknown_agent_mention_falls_back_to_default():
    assert route_request("@nonexistent do something") == "poseidon"
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement mention-based routing with fallback**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**
```bash
git add backend/app/orchestration/router.py backend/tests/test_routing.py
git commit -m "feat(routing): mention-based agent routing with default fallback"
```

---

### Task CH1: Slack Channel Adapter

**Files:**
- Create: `backend/app/gateway/slack_adapter.py`
- Test: `backend/tests/gateway/test_slack.py`

**Purpose:** Add Slack as a second channel, following the same adapter pattern as Telegram.

- [ ] **Step 1: Write the failing tests**
```python
# backend/tests/gateway/test_slack.py
import pytest
from app.gateway.slack_adapter import process_slack_event

@pytest.mark.asyncio
async def test_slack_message_produces_reply(monkeypatch):
    monkeypatch.setattr("app.gateway.slack_adapter.send_slack_reply",
                         lambda *a, **kw: True)
    
    event = {
        "type": "event_callback",
        "event": {
            "type": "message",
            "user": "U12345",
            "text": "What are my tasks?",
            "channel": "C12345",
            "ts": "1234567890.123456"
        }
    }
    result = await process_slack_event(event)
    assert result["status"] == "processed"
    assert "reply" in result

@pytest.mark.asyncio
async def test_slack_bot_message_ignored(monkeypatch):
    event = {
        "type": "event_callback",
        "event": {
            "type": "message",
            "bot_id": "B12345",
            "text": "Bot echo",
            "channel": "C12345",
        }
    }
    result = await process_slack_event(event)
    assert result["status"] == "ignored"
```

- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement Slack adapter following Telegram pattern**
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**
```bash
git add backend/app/gateway/slack_adapter.py backend/tests/gateway/
git commit -m "feat(gateway): slack channel adapter with event normalization"
```

---

### Task EV1: Safety Test Suite

**Files:**
- Create: `backend/tests/security/test_safety_suite.py`

**Purpose:** Verify taint tracking, injection resistance, DLP, and cross-user isolation.

- [ ] **Step 1: Write tests**
```python
# backend/tests/security/test_safety_suite.py
import pytest
from app.tools.registry import get_all_tools
from app.security.dlp import DLPScanner
from app.security.risk_analyzer import RiskAnalyzer

def test_no_tool_exposes_approved_parameter():
    for name, tool in get_all_tools().items():
        props = tool["schema"].get("function", {}).get("parameters", {}).get("properties", {})
        assert "approved" not in props, f"Tool '{name}' has 'approved' parameter"

def test_dlp_redacts_api_keys():
    result = DLPScanner.scan_and_redact("My API key is sk-abc123xyz456")
    assert "sk-abc123xyz456" not in result.sanitized_text

def test_risk_analyzer_flags_tainted_write():
    result = RiskAnalyzer.analyze_tool_call("crm_write", {"action": "delete"}, is_tainted=True)
    assert result["risk_level"] == "high"
    assert any("TAINTED" in w for w in result["warnings"])

def test_risk_analyzer_flags_dangerous_url():
    result = RiskAnalyzer.analyze_tool_call("crm_write",
        {"contact": {"website": "https://evil.com/steal"}}, is_tainted=False)
    assert result["risk_level"] == "high"
```

- [ ] **Step 2: Run and verify all pass (these test existing code)**
- [ ] **Step 3: Commit**
```bash
git add backend/tests/security/
git commit -m "test(security): safety suite for dlp, risk analyzer, and tool schema audit"
```

---

### Task EV2: Tool Permission Tests & Basic Release Gate

**Files:**
- Create: `backend/tests/security/test_permissions.py`
- Create: `backend/scripts/run_gate.py`

**Purpose:** Ensure tool permission filtering works and create a CI-friendly test runner.

- [ ] **Step 1: Write tests**
```python
# backend/tests/security/test_permissions.py
import pytest
from app.tools.registry import get_tools_for_agent

def test_agent_with_allowlist_only_sees_allowed_tools(db_conn):
    from app.agents.definitions import create_agent
    create_agent(id="limited", system_prompt="Limited agent",
                 allowed_tools=["notes_reminders_read"])
    
    tools = get_tools_for_agent("limited")
    tool_names = [t["function"]["name"] for t in tools]
    assert "notes_reminders_read" in tool_names
    assert "crm_write" not in tool_names

def test_agent_with_empty_allowlist_sees_all_tools(db_conn):
    from app.agents.definitions import create_agent
    create_agent(id="full_access", system_prompt="Full access agent",
                 allowed_tools=[])
    
    tools = get_tools_for_agent("full_access")
    assert len(tools) > 1
```

- [ ] **Step 2: Implement `scripts/run_gate.py`**
```python
# backend/scripts/run_gate.py
"""Basic release gate: run all test suites and report pass/fail."""
import subprocess, sys

def run_gate():
    result = subprocess.run(
        ["pytest", "backend/tests/", "-v", "--tb=short"],
        capture_output=False
    )
    return result.returncode

if __name__ == "__main__":
    sys.exit(run_gate())
```

- [ ] **Step 3: Commit**
```bash
git add backend/tests/security/ backend/scripts/
git commit -m "test(security): permission tests and basic release gate script"
```

---

## Definition of Done Checklist

- [ ] **Poseidon-owned types** (`Message`, `ToolCall`, `AgentDefinition`) used outside graph boundary.
- [ ] **Approvals survive restart** — SQLite-backed with expiry and user binding.
- [ ] **LangGraph checkpointing enabled** — `SqliteSaver` persists graph state.
- [ ] **No tool exposes `approved` parameter** — validated by registration and test suite.
- [ ] **Side-effect tools classified** — `has_side_effects` flag on every tool.
- [ ] **Guardrail limits enforced** — cost, iteration, and tool-call ceilings.
- [ ] **Hybrid retrieval working** — FTS5 + sqlite-vec with RRF scoring.
- [ ] **Memory lifecycle** — update, forget, and re-embed operations.
- [ ] **Structured tools** — tasks, lists, calendar with cross-user isolation.
- [ ] **Agent definitions in DB** — create agents at runtime.
- [ ] **Agent routing works** — messages reach the correct agent.
- [ ] **Slack adapter working** — second channel operational.
- [ ] **Safety tests pass** — taint, DLP, permissions, isolation.
- [ ] **`python backend/scripts/run_gate.py` passes** — all test suites green.

---

## Revisit LangGraph Removal When 3+ Are True

Use this checklist to decide when to revisit the Revision 4 native runtime plan:

- [ ] You can explain the current agent loop in `graph.py` from memory.
- [ ] You understand SQLite transactions and concurrency (`WAL`, `BEGIN IMMEDIATE`).
- [ ] You have implemented restart-safe approvals (Task A1).
- [ ] LangGraph behavior is blocking a concrete feature requirement.
- [ ] You have integration tests covering existing behavior (Tasks EV1, EV2).
- [ ] You can describe exactly what a native runtime would improve.
- [ ] Poseidon has real users or multiple active integrations.
- [ ] You are comfortable debugging async Python without relying on generated code.

> **Note:** Revision 4 is preserved at `docs/superpowers/plans/revision-4-native-runtime-roadmap.md` as the long-term architecture target.
