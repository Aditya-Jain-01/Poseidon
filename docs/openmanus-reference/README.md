# OpenManus backend reference pack

1. **A WebSocket subscription and a run have separate lifetimes.** The web fork starts a run from an HTTP request and uses another connection to report progress. Closing the connection unregisters its callback. Use the status endpoint to confirm the outcome. [Start and status routes](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L108-L143) · [WebSocket cleanup](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L304-L313) · [Workflow trace](workflows.md)
2. **Workspace files survive independently of chat history.** The web fork keeps active results in a Python dictionary and stores generated files and logs on disk. A browser can rediscover files after the worker restarts, but the original chat session lookup depends on the old process state. [Session and directory setup](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L41-L67) · [Workspace listing](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L382-L433) · [Data sheet](spec-sheets.md)
3. **Stop acknowledgment and execution completion can diverge.** The route immediately reports stopped. Execution checks a shared cancellation flag, and the background handler can later write a completion result. Adopt a monotonic state transition so a late result cannot overwrite a confirmed cancellation. [Stop route](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L145-L156) · [Worker completion](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L681-L729) · [Adaptation sketch](patterns.md)

## Read in this order

| Section | What it answers |
| --- | --- |
| [Architecture map and inventory](architecture.md) | Which clients and processes exist, where state lives, and where requests cross a boundary. |
| [Three workflow traces](workflows.md) | How submit and live progress, reload and file retrieval, and stop and retry behave. |
| [API and data spec sheets](spec-sheets.md) | Request and event shapes, permissions, failure responses, entity relationships, and storage authority. |
| [Operational behavior](operations.md) | Startup, dependencies, logging, timeouts, retry behavior, and verification limits. |
| [Five patterns to adapt](patterns.md) | What to borrow and how to make it fit a smaller backend. |

## Scope and evidence

The project is [FoundationAgents/OpenManus](https://github.com/FoundationAgents/OpenManus/tree/3309bf4e416fb1c74b008f3e86494439a31bad53). The web workflows come from [YunQiAI/OpenManusWeb](https://github.com/YunQiAI/OpenManusWeb/tree/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f), a different codebase with its own routes, planning implementation, and deployment behavior. This pack gives upstream context and traces the fork's served browser client. The primary snapshots are upstream commit 3309bf4 and web fork commit 3ceaa91.

- **Confirmed in code** means the cited source implements the behavior.
- **Observed at runtime** is reserved for behavior reproduced by a check described in the pack.
- **Inferred** means the conclusion follows from control flow or state boundaries and was not reproduced in a full deployment.

The pack uses synthetic examples. A full browser-to-provider run, cancellation while a provider call is in flight, and behavior with concurrent production traffic were not verified. See [operational verification](operations.md) for the exact checks and limits.
