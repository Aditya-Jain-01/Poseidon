# Remaining Poseidon release spec

A user can ask Poseidon to review a project, see Knowledge gather cited evidence, and see Planner turn the evidence into a proposed next step. The user can inspect or stop the run, approve a specific decision or reminder, and return after a restart. The user can also preview, save, and enable a custom agent, or edit a draft generated from chat.

## Shared decisions

- Keep team mode opt-in behind `poseidon_team_enabled`, default off. Direct chat and explicit agent selection retain their existing behavior. Team admission derives actor identity server-side and reuses SQLite and LangGraph. Startup resumes eligible durable work within the remaining deadline and respects active leases.
- Treat a root run as the visible chat turn. Knowledge, Planner, and previews use isolated checkpoints. Only the root may record a regular conversation turn. Reuse persisted root and child budgets. Count supervisor model and tool calls against root limits and retain one active child at a time.
- Derive tool and source scope from the admitted snapshot, the current profile, and the caller's permitted scope. Pass Planner only validated findings from a completed dependency on the same root. Source access is checked when evidence is used and when results are delivered again.
- Action proposals are data. An approval binds the owner, root and exact arguments. Recheck current grants and cancellation before executing. A local action must have a stable idempotency key and one durable receipt. If an effect cannot be reconciled after interruption, report it as uncertain.
- Use the HTTP boundary for team behavior and the actual user interaction for frontend tests. Use fictional Atlas and exam notes, disposable databases, and scripted model responses for regression. Use the same configured local model and equivalent source access in live direct and team comparisons.
- The existing chat shell, inspector, and agent editor are the UI boundaries. Use only documented status, approval, and cancellation controls, with the same accessible labels and behavior after refresh. Scope excludes a replacement shell, additional connectors, nested delegation, scheduled routines, and a default-on rollout.
