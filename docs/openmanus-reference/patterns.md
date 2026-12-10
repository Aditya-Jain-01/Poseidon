# Five backend patterns to adapt

Each observation is confirmed in the cited code. The adaptation is a proposed design for a smaller app.

| Pattern | What it solves and where it appears | Trade-off and adaptation |
| --- | --- | --- |
| Return an ID before executing long work | The web fork allocates a session and registers a FastAPI background task before returning. Clients can display an immediate receipt and subscribe separately. [Submit route](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L108-L132) | In-process background work has low infrastructure cost. It disappears on process failure. Start with a SQLite run row and a single process that reads pending rows. Persist an owner and idempotency key in the same transaction as the user message, then return the run ID. |
| Pair live updates with a status read | A WebSocket reports current state and progress. A separate GET reads the session result. [Socket and status routes](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L134-L313) | Multiple delivery paths can disagree. Use one persisted state, consistent event envelopes, and monotonic sequence numbers if replay matters. On reconnect, GET the snapshot and subscribe after its last sequence. Stream milestones suitable for users and keep diagnostic content in logs. |
| Make a run finite | Upstream bounds the number of steps. The planner exposes step status, making units of work explicit. [Agent loop](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/app/agent/base.py#L105-L140) · [Planning flow](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/app/flow/planning.py) | A step count alone cannot limit a single slow call. A smaller app can set one overall deadline, one per-call deadline, and one step limit. Record which limit ended the run so users can distinguish an incomplete outcome from a complete one. |
| Keep artifacts tied to their run | The web fork gives sessions a workspace folder and lists generated files. [Workspace allocation and listing](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L61-L67) · [File inventory](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L382-L433) | Files are easy to inspect, while their ownership and lifecycle need an application record. Store an opaque artifact ID, owner, run ID, media type, and internal locator. Resolve the locator server-side and authorize each read. Pass an explicit workspace path to the runner so concurrent jobs do not depend on process-wide working directory changes. |
| Use cooperative cancellation with a single terminal writer | The web fork exposes a cancellation flag to the planner, alongside an immediate stopped mutation in the HTTP handler. [Stop handler](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L145-L155) · [Planner invocation and final write](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L680-L728) | A stop request can race with completion. Have the control route record a request, then let the worker acknowledge cancellation after it stops at a safe point. Give retry its own linked run and carry forward only outputs that are safe to reuse. Keep irreversible effects and receipts visible. |

## Minimal persistence and cancellation sketch

```text
submit(owner, conversation, request_key, text):
    transaction:
        return existing run if owner plus request_key already exists
        insert user message
        insert queued run referencing that message
    return run ID

request_stop(owner, run):
    authorize the run
    conditionally change queued or running to cancel_requested
    return the recorded state

finish(run, outcome):
    transaction:
        conditionally transition the expected run state to its terminal state
        write the final assistant message only if the completion transition wins
        append a user-visible terminal event with its sequence number
```

In a single-process app, an in-memory signal can wake the worker and a small local database can retain the run state. Test the order in which cancellation and completion can arrive, plus the effect of reconnecting after either outcome.
