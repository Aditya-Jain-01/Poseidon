# Poseidon backend architecture guide

Audit baseline: local working tree at fbc9b91 plus outstanding changes. Git history records per-run tool grants at c8d7838 and durable Knowledge delegation at fbc9b91. Team planning, approvals and builder features in the checkout extend that baseline. Deployment assumption: one trusted operator, one backend process, local files. See [audit](engineering-audit.md) for evidence limits.

```mermaid
flowchart LR
  C[React client] -->|HTTP JSON| A
  T[Telegram] -->|updates| A
  subgraph P[One FastAPI process]
    A[Transport and identity] --> G[Graph runtime]
    A --> S[Team supervisor and recovery coroutine]
    S -->|root and child runs| G
    G --> R[Tool registry and policy]
    G --> M[Memory engine]
    R --> B[Brain retrieval]
  end
  G -->|resume state| K[(SQLite checkpoints)]
  S -->|leases and receipts| D[(Application SQLite)]
  R -->|local effects| D
  M --> D
  B -->|chunks and ranks| D
  B -->|verify source bytes| V[Markdown vault]
  G -->|async completion request| L[Configured model endpoint]
```

## Ingress and direct chat

Lifespan validates network configuration, initializes storage and the checkpoint saver, reconciles approvals and manages background tasks. Router-level dependencies protect web, memory, agents and trajectory APIs. Loopback configuration plus a loopback peer grants operator identity. Remote callers need the bearer credential and receive the same local owner identity. Telegram checks sender IDs separately. Treat deployment behind a local reverse proxy as a distinct trust decision. [Startup](../backend/app/main.py) · [Identity](../backend/app/security/identity.py)

```mermaid
sequenceDiagram
  participant U as Web client
  participant A as POST /chat
  participant G as HarnessRuntime
  participant L as Model
  participant T as Tool policy and registry
  U->>A: Text, thread and optional agent
  A->>G: Trusted actor, conversation key and fresh run ID
  G->>L: Persona, selected context and tool schemas
  L-->>G: Reply or proposed calls
  opt Proposed tool
    G->>T: Check current scope, policy and limits
    T-->>G: Result, denial or approval request
  end
  G-->>A: Reply or interrupted state
  A-->>U: JSON with run ID and approval if pending
```

The direct route awaits the graph and returns JSON. A missing thread uses the compatibility default. An unknown agent yields 422, a paused harness 423, a rate limit 429 and an unexpected downstream exception 502. A completed turn uses run ID as its persistence key. A retried HTTP POST generates a fresh ID. The route ID therefore protects replay inside one execution, while client retries have a different identity. [Chat](../backend/app/api/chat.py) · [Runner](../backend/app/runtime/runner.py) · [Graph](../backend/app/runtime/graph.py) · [Turn persistence](../backend/app/memory/memory_engine.py)

## Team workflow and approval

1. POST /runs/team checks opt-in and actor, constructs an event, admits it with request ID and input hash, schedules it and returns 202. TeamStore owns root/child transitions, budgets, deadlines and leases. A unique owner/request pair identifies the root; parent/call identifies a child. [Routes](../backend/app/api/runs.py) · [SQL](../backend/app/storage/migrations.py) · [Store](../backend/app/orchestration/store.py)
2. TeamRunner builds the supervisor tool catalog from current profiles. Delegation resolves a target, intersects selected sources with ownership and grants, persists the child scope and calls the checkpointed worker. A child has its own checkpoint. Planner consumes validated same-root Knowledge evidence. Delivery rechecks citations. [Supervisor](../backend/app/orchestration/supervisor.py) · [Service](../backend/app/orchestration/service.py) · [Worker](../backend/app/orchestration/worker.py)
3. A proposed local action parks the root. The approval endpoint resolves the owner and exact pending decision. TeamActions.resolve records the local effect and its receipt in the same database transaction. Repeating an identical decision returns its receipt. A cancellation or changed grant can preclude execution. On startup the recovery coroutine scans unfinished roots and respects live child leases. [Team actions](../backend/app/orchestration/actions.py) · [Approval tests](../backend/tests/test_team_approvals.py) · [Recovery tests](../backend/tests/test_team_recovery.py)

## Knowledge, context and integrations

Agent definitions live in soul files. Creation, revision-checked edits, enable checks and disposable previews are separate paths. Provider resolution selects a configured endpoint. The gateway calls the model with message objects and optional tool schemas. Local-first describes deployment and storage; inference destination depends on configuration. [Profiles](../backend/app/agents/profiles.py) · [Agent routes](../backend/app/api/agents.py) · [Inference](../backend/app/agents/qa_agent.py)

Working history is a process cache backed for completed turns by durable SQLite rows. Episodic events support recall and consolidation, semantic memory supplies facts, procedural memory supplies skills. MemoryEngine.hydrate_context selects and formats context; record_turn delegates the durable write before appending to the working session. Consolidation can run asynchronously. Each representation adds another scope, freshness and deletion obligation. [Memory engine](../backend/app/memory/memory_engine.py) · [Episodic store](../backend/app/memory/episodic_store.py)

Brain indexes source files into owned source rows, chunks, embeddings, FTS entries and derived topic links. search_passages filters eligible sources and embedding model/dimension, scores vectors in Python, fuses top semantic and lexical ranks, caps results per path and verifies file content hashes before returning evidence. If an indexed file changed, its stale passage is withheld. [Ingestion](../backend/app/brain/service.py) · [Retrieval](../backend/app/brain/retrieval.py)

The registry describes callable tools and availability, ToolAccess mediates the graph interface, and graph execution checks authority again. External-result taint propagates into subsequent decisions. Built-ins execute within the process. Telegram and configured inference providers are real integration boundaries. The Composio Google Calendar integration adds five reviewed external HTTP handlers for approved primary-calendar reads, availability, creation, updates, and deletion, with fixed destinations/actions, configured account ownership, and bounded inputs and responses. Creation, updates, and deletion are classified as writes: exact-argument approval and a durable execution claim precede the single remote POST. Unconfirmed writes stop as uncertain and are not automatically replayed. Update/delete handlers verify the expected event ID, title and times with a fresh lookup before writing; they reject guest, recurring, all-day, and non-owner events. This lookup is not an atomic version lock. Availability uses free/busy and never treats provider errors as free time. No attendees or invitations are supported. It runs within the existing execution guard; it is not a general plugin sandbox. Other external handlers and MCP execution remain disabled, and Slack remains a catalog placeholder. [Registry](../backend/app/tools/registry.py) · [Access](../backend/app/tools/access.py) · [Calendar adapter](../backend/app/tools/composio_calendar.py)
