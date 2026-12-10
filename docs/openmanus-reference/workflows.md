# Three end-to-end workflows

The browser traces apply to **YunQiAI/OpenManusWeb**, revision `3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f`. Upstream has a separate one-prompt command line entry point. It creates an agent, awaits its run, and cleans up the agent before exit. The browser routes below come from the fork. Evidence labels apply to source inspection and consequences deduced from the source. [Upstream CLI](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/main.py).

## 1. Send a message and receive progress and the result

```mermaid
sequenceDiagram
    actor U as User
    participant B as Browser page
    participant A as FastAPI and session map
    participant W as Background task in API process
    participant L as Configured model
    participant F as Workspace and logs
    U->>B: Submit a nonempty prompt
    B->>A: POST /api/chat with prompt
    A->>A: Validate body and allocate UUID, state and cancel event
    A->>F: Create job workspace
    A-->>B: HTTP 200 with session_id and workspace
    A-)W: Run process_prompt after sending HTTP response
    B->>B: Append user message to page
    B->>A: Connect WebSocket for session_id
    A-->>B: Initial status and progress snapshot
    par Background execution
        W->>W: Record prompt in tracker and create planning flow
        W->>L: Await model responses for plan and execution
        L-->>W: Model responses
        W->>F: Write logs and any generated files
        W->>A: Record the terminal status and result in RAM
    and WebSocket subscription
        A-->>B: Progress frames while processing
    end
    alt Socket sends a terminal frame with result
        A-->>B: Terminal status and whole result
        B->>B: Append result and re-enable composer
    else Worker changes status during polling and result frame is skipped
        A-->>B: Socket closes without a rendered reply
        Note over B,A: GET /api/chat/{id} can read the surviving result
    end
```

1. **Confirmed in code.** The composer trims input and ignores blank input. The page guards duplicate concurrent submits within its own instance and clears the input immediately. The API body model declares a string prompt without a minimum length. The route generates a UUID, creates a workspace and a cancellation event, and schedules an in-process FastAPI background task. The submit route does not require caller identity or check owner permissions. [Composer](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_chatManager.js#L29-L47), [browser submit](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L96-L137), [body and create route](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L80-L131).
2. **Confirmed in code.** The API returns the ID before the work finishes. The page appends the user bubble only after that response. The worker adds the prompt to the in-memory tracker when execution starts, invokes the planning flow with a fresh Manus agent, and records the final result in the in-memory session dictionary. Workspaces and log files can be written separately. There is no transaction tying the prompt, result and files together, and no durable transcript commit at acceptance or completion. [Worker setup](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L527-L601), [tracker communication](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/thinking_tracker.py#L99-L110), [execution and terminal writes](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L681-L728).
3. **Confirmed in code.** The WebSocket accepts a session ID and checks that the ID is in the map. It sends initial status and progress, then polls at about 200 ms and emits progress or log updates. Tracker callbacks provide another path to deliver progress. The browser opens an assistant bubble when a terminal frame includes a result. It does not append incremental assistant text from this WebSocket. The protocol can return terminal `completed`, `error` or `stopped` status and closes the connection after the loop. [WebSocket snapshot](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L157-L186), [polling and close](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L205-L312), [browser terminal handling](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L139-L188).
4. **Inferred failure path.** If the terminal update lands after the socket body last checked for a result but before the next loop condition, the loop exits because status is no longer `processing`; it then skips the fallback because the result is truthy. A late subscriber has the same hazard: its initial snapshot has terminal status but omits result, and the loop never starts. The status snapshot can re-enable the composer without rendering the answer. After a close, the page tries to reconnect; it does not automatically fetch the result with GET. The result is recoverable by ID while that process survives. A thrown worker exception sets an error string and state, subject to the same delivery condition. A failure returned by the planning flow as a string can be labeled `completed` by the wrapper. [WebSocket branch conditions](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L176-L186), [conditional terminal send](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L264-L312), [result lookup](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L133-L142), [worker status writes](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L705-L728), [planning catch returns text](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/flow/planning.py#L95-L102).
5. **Confirmed in code.** Disconnecting the subscriber only unregisters the callback in the WebSocket handler. It does not request cancellation. **Inferred from the independently scheduled worker.** The run can finish after the page disconnects, while its result remains in RAM and its files may remain on disk. There is no saved partial assistant bubble to recover after a refresh. [task registration](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L119-L131), [socket disconnect handler](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L303-L312), [client rendering](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L139-L158).

## 2. Reload a page or look up a previous result

```mermaid
sequenceDiagram
    actor U as User
    participant B as Browser page
    participant A as FastAPI
    participant R as In-memory session map
    participant D as Workspace filesystem
    U->>B: Refresh page
    B->>A: GET /
    A-->>B: Fresh page and JavaScript
    B->>B: Initialize with empty transcript and null session ID
    B->>A: GET /api/files
    A->>D: Scan workspaces and supported file metadata
    D-->>A: Existing generated files
    A-->>B: Rebuild files panel
    opt A caller retained the session ID
        B->>A: GET /api/chat/{id}
        A->>R: Look up the task and refresh its log field
        alt Session still in process memory
            R-->>A: Status, result and workspace
            A-->>B: HTTP 200 task record
        else Session missing after restart
            A-->>B: HTTP 404
        end
    end
```

1. **Confirmed in code.** The page starts with `sessionId = null`. The chat manager's user, assistant and system bubbles are DOM elements, and startup loads files without reading session history. The Clear control clears rendered chat only. Each later Send uses the create route with a single prompt. A continuous-looking transcript in one page does not carry the earlier transcript to a newly created task. [page initialization and Clear binding](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L9-L55), [POST payload](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L107-L126), [DOM insertion](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_chatManager.js#L43-L75), [clear implementation](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_chatManager.js#L104-L107).
2. **Confirmed in code.** The task map is process memory. Status lookup by a retained ID returns the current dictionary after it refreshes the log field. A missing ID produces HTTP 404. The files panel gets fresh disk metadata through a separate endpoint that scans supported files; startup does not hydrate the map from that filesystem tree. The status lookup checks presence, with no owner field or identity dependency on this route. There is no server-side Save Conversation operation on the traced path. [map and startup](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L41-L76), [GET task](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L133-L142), [workspace listing](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L381-L433).
3. **Inferred failure path.** After an API restart, the same ID gets HTTP 404 while surviving workspace artifacts can still appear in the next page load. A normal reload loses the page transcript even if the server stays up because the browser does not retain the ID or repopulate the messages. A client that retained the ID can manually read the same process's result via GET. It cannot restore multi-turn history or resume the old task after restart using these routes. A workspace appears in the list only when supported files exist. [page initialization](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L9-L41), [task lookup](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L133-L142), [workspace filtering](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L382-L433).

## 3. Stop or retry a reply

```mermaid
sequenceDiagram
    actor U as User
    participant B as Browser page
    participant A as FastAPI and session map
    participant W as Planning flow
    U->>B: Click Stop while processing
    B->>A: POST /api/chat/{id}/stop
    A->>A: Check ID, set cancel event, store stopped state
    A-->>B: HTTP 200 stopped
    B->>B: Display stopped notice and enable Send
    alt Worker has not entered execution
        W->>A: Observe event and exit with stopped result
    else Worker is awaiting a planning or execution step
        W->>W: Continue until a cooperative check
        W-->>A: Return accumulated result plus cancel notice
        A->>A: Wrapper can record completed
    end
    opt User wants to try again
        U->>B: Resubmit prompt
        B->>A: POST /api/chat
        A-->>B: New UUID and independent task
    end
```

1. **Confirmed in code.** Stop is enabled for the active request in the browser. The stop handler checks ID existence, sets the event when present, and overwrites the session's status and result without checking its prior state. The browser immediately renders a local stop notice and re-enables input after HTTP success. The endpoint can also return 404, which the page renders as a system error with its HTTP status. [stop button and browser handling](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L43-L55), [stop request handler](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.js#L191-L212), [stop API](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L144-L155).
2. **Confirmed in code.** The worker checks the event before entering the flow. The flow checks between steps, after initial plan construction, and may return accumulated output plus a cancellation notice as a normal string. The wrapper marks a normal return `completed` unconditionally. Actual `asyncio.CancelledError` goes through a separate handler that marks `stopped`. There is no file rollback in either route. [worker cancellation checks](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L663-L691), [planning cancellation boundary](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/flow/planning.py#L59-L102), [terminal writes and cleanup](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L692-L767).
3. **Inferred failure path.** A stop request during an awaited step can acknowledge `stopped` while execution continues. The server can subsequently report `completed` with partial output and a cancellation notice if the flow returns normally. Previous files or logs stay on disk. The next Send creates a fresh ID and a fresh workspace, without a checkpoint, deduplication key or retry linkage. A closed socket's reconnect routine only reconnects to the existing ID; it does not restart work. Its nominal attempt cap can reset because its scheduled callback calls `connect`, which resets the counter. [terminal writes](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L690-L728), [new-session allocation](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L107-L131), [client socket reconnect](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_websocketManager.js).

No live provider, tool execution, or real conversation was needed for these traces. The terminal-frame and cancellation races above are inferred from control flow.
