# Improvement roadmap

Proposals awaiting approval. See the [finding register](engineering-audit.md) for evidence, trade-offs, effort and severity. Each row is a separately reviewable change.

The follow-up [LangGraph and agent review](langgraph-agent-review.md) adds the reproduced tool-batch stop issue and proposed checks for delegation accounting and evidence redelivery. Use the [ledger](state.md) for the current release and implementation handoff.

| Order | Priority | Scope | Acceptance check |
|---|---|---|---|
| 1 | P1 A1 | Fix incomplete restart history | Record A, recreate the store, record B, then get the run through the active instance and a fresh instance. Both return A then B once. |
| 2 | P1 A2 | Make durable event ordering atomic and persistence failures visible | Two concurrent recorders retain both events. An injected storage error produces a diagnostic without private payloads. |
| 3 | P1 A3 | Keep recovery alive across transient scan failures | Fail one unfinished-root scan, restore SQLite and observe eventual processing with bounded retry and clean shutdown. |
| 4 | P1 A4 | Define audit payload and retention contract | Synthetic sensitive prose is absent from default audit rows and gateway output. Operator still sees cause, status and run ID. |
| 5 | P2 A8 | Decide direct-chat retry contract | Replay one client ID after a lost response. Observe one run and one turn; conflicting input gets an explicit response. |
| 6 | P2 A7 | Capture comparable live evaluation evidence | Same model, granted sources and prompt for paired cases. Human checks conflicting citations; absent usage remains unknown. |
| 7 | P2 A5 | Benchmark Brain search | Record recall, p50/p95 and peak allocation on synthetic corpora at three sizes; compare against FTS-only. |
| 8 | P2 A6 | Reproducible environment | Fresh install resolves the tested dependency set and resumes a checkpoint fixture. |
| Later | P3 | Broader storage or execution infrastructure | Revisit when measured contention, multiple hosts or untrusted plugins change deployment requirements. |

P0 is reserved for established critical correctness or security defects. Current evidence supports starting at P1. For each approved item, explain the failure and alternatives, settle the invariant with the owner, add a failing behavioral check, make the smallest fix, verify, and record the accepted decision in adr/.
