# API and data spec sheets

**Scope.** The HTTP and WebSocket contracts here come from OpenManusWeb at commit `3ceaa91`. The browser served at `/` uses these routes. Upstream main has separate CLI, MCP, and optional A2A entry points. The A2A launcher uses an in-memory task store, advertises push notifications and no streaming, and its executor rejects cancellation. It is independent of the web fork's chat contract. [Web route registration](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L80-L105) · [Upstream CLI](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/main.py) · [A2A setup](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a/app/main.py#L24-L28) · [A2A cancellation](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a/app/agent_executor.py#L65-L69)

## API sheet

**Confirmed in code.** The core routes below have no authenticated caller or owner binding in their handlers. A session ID is an existence check. Authentication used for model calls is a separate boundary. FastAPI status codes are inferred from the otherwise default response declarations and explicit exceptions, unless an exception status is directly set by the handler.

| Action and caller | Input | Output | Validation, permissions, and errors |
| --- | --- | --- | --- |
| [POST /api/chat](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L80-L131) from the composer | JSON with string `prompt` | HTTP 200 with `session_id` and relative `workspace`; starts background work | The page rejects blank input, while the server declares a string with no minimum length. A missing or invalid body gives framework validation error, normally 422. There is no prior conversation ID or retry ID. |
| [WebSocket /ws/{session_id}](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L157-L312) from the live progress panel | Session ID in path | JSON snapshot, progress frames, and a possible terminal result, then close | Accepts before look-up. Unknown ID produces a JSON error and closes. The handler checks existence only. There is no event cursor. |
| [GET /api/chat/{session_id}](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L133-L142) from a caller that retained the ID | Session ID in path | Current record with `status`, `result`, `log`, `workspace`, and optional fields added by the worker | 404 when missing, including after process state is lost. The served page does not use this route to restore the transcript. The handler refreshes the record's log field before returning it. |
| [POST /api/chat/{session_id}/stop](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L144-L155) from Stop | Session ID in path, no body | HTTP 200 with `status: stopped` | 404 for unknown ID. Signals cancellation when a flag is present and immediately updates the live record. There is no state precondition or separate worker acknowledgment in this route. A retry is another POST to the create route, which allocates a fresh ID. |
| [GET /api/files](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L382-L433) from the files panel | No input | `workspaces[]` with name, relative path, modified time, and file metadata | Scans the workspace on each request. Empty results are an empty list. Includes supported top-level file types; no per-owner filter. |
| [GET /api/files/{file_path:path}](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L495-L525) from a file selection | Relative path from file metadata | JSON with name, path, type, and text content | Handler performs a filesystem path check rather than session ownership. Explicit 403 for its denied-path branch, 404 for no file, and 500 for read errors. |
| [Log list, parsed log and per-session log routes](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L435-L493) used by log views | Optional list limit, log selector or parsed flag depending on route | File metadata, raw log text, or parsed log structure | Missing named log gives 404. The [per-session route](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L785-L809) rejects an unknown live session with 404. |

### Live protocol and completion

1. HTTP submission returns a session ID. The browser connects the socket separately.
2. The socket sends a snapshot with `status`, `log`, `thinking_steps`, and `logs`. This snapshot has no `result`.
3. While the status is `processing`, the polling body checks for system log deltas, session log deltas, step deltas, tracker log deltas, and then a result, in that order. Tracker callbacks may also send updates between polling frames. Updates can repeat after reconnect. No assistant token frames or sequence numbers are defined.
4. When it sends a terminal result, the socket uses the current `status` of `completed`, `stopped`, or `error` with `result` and progress fields, then closes. A successful transport close does not establish application success. **Inferred:** if status becomes terminal before the next loop and the result is truthy, the fallback guarded by a falsey result sends nothing. Read the HTTP status record to verify while it exists. [Snapshot and polling](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L157-L305) · [Browser terminal handler](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L139-L188)

### Sanitized request and event examples

The examples are illustrative. `11111111-1111-4111-8111-111111111111` is a synthetic session ID.

```text
Send:
  POST /api/chat
  {"prompt":"Summarize the three fictional Atlas milestones."}
  200 {"session_id":"11111111-1111-4111-8111-111111111111","workspace":"job_11111111"}
  WS snapshot {"status":"processing","log":[],"thinking_steps":[],"logs":[]}
  WS terminal {"status":"completed","result":"Atlas has three milestones.","log":[],"thinking_steps":[],"system_logs":[],"logs":[]}

Read a retained result:
  GET /api/chat/11111111-1111-4111-8111-111111111111
  200 {"status":"completed","result":"Atlas has three milestones.","log":[],"workspace":"job_11111111"}
  On an unknown ID the handler returns 404 {"detail":"Session not found"}.

Stop and retry:
  POST /api/chat/11111111-1111-4111-8111-111111111111/stop
  200 {"status":"stopped"}
  Retry by submitting the prompt again to POST /api/chat and subscribing to its new ID.
```

## Data sheet and logical ERD

This diagram represents code and storage relationships. There are no SQL tables or migrations in the traced routes. The links between a session, cancellation flag and evidence are dictionary keys or paths. The browser transcript has no durable account or conversation foreign key.

```mermaid
erDiagram
    LIVE_SESSION ||--o| CANCEL_FLAG : "keys by session ID"
    LIVE_SESSION ||--o{ PROGRESS_ENTRY : "tracks by session ID"
    LIVE_SESSION ||--o| WORKSPACE : "references path while alive"
    WORKSPACE ||--o{ ARTIFACT : "contains"
    WORKSPACE ||--o| RUN_LOG : "correlates by job name"
    BROWSER_PAGE ||--o{ DISPLAY_MESSAGE : "renders in DOM"
    BROWSER_PAGE }o--o| LIVE_SESSION : "holds current ID"
```

| Entity | Ownership, keys, and lifecycle | Authority and copies |
| --- | --- | --- |
| Live session | Server-generated UUID. State changes from processing to a terminal label. There is no user owner field, cross-process lookup, or transactional state transition in this path. | Process dictionary is the authority for GET status and result. Snapshot and rendered reply are projections. [Create and read](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L108-L142) · [Final writes](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L690-L728) |
| Cancel flag and progress entries | Cancellation event and tracker collections keyed by session ID. Tracker labels are internal and distinct from the chat record's status. | In-memory flag drives cooperative checks. Tracker updates and parsed logs furnish operational evidence, with no durable replay cursor. [Cancel flag](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L119-L155) · [Tracker](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/thinking_tracker.py#L10-L63) |
| Workspace, artifact, and run log | Per-job directory name uses the first eight UUID characters. Artifact metadata comes from the directory scan. The log is correlated by job name. | Filesystem is authoritative for the content. A restarted process may list surviving files while having no live task reference. No database transaction groups files, logs, and result. [Paths](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L41-L67) · [File scan](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L382-L433) |
| Browser messages and ID | Each page holds a current ID and generates DOM bubbles. The prompt is placed in a user bubble after HTTP acceptance. | The displayed transcript is an ephemeral UI record. There is no persisted client or server transcript in this workflow. [Browser startup and submission](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L9-L137) · [Rendering](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_chatManager.js#L43-L75) |
| Upstream message memory | Python message objects carry a role and content, with optional tool associations. Agent runs append the supplied user input to memory. | Runtime working context. It has a different lifetime and data model from the fork's session dictionary. [Upstream schema](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/app/schema.py) · [Run loop](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/app/agent/base.py#L75-L140) |
