# Architecture map

**Confirmed in code.** Upstream OpenManus is a Python agent runtime with several entry points. Its CLI, planning runner, and MCP client are alternate ways to launch work. The web fork packages its own agent and planning code inside the FastAPI process. The browser does not send chat requests to the upstream CLI or the upstream MCP server.

```mermaid
flowchart LR
    B["Browser<br/>connected interface"]
    T["Terminal caller"]
    MX["MCP caller"]
    AX["A2A client"]
    PN["A2A push destination<br/>when configured by client"]
    EXT["Model provider<br/>runtime configuration selects endpoint"]
    MCP["Configured MCP services<br/>upstream MCP-capable modes"]
    SB["Daytona sandbox service<br/>optional upstream mode"]
    FS[("Web fork filesystem<br/>workspace files and logs")]
    CFG[("Local configuration<br/>config TOML")]

    subgraph WEB["OpenManusWeb · one FastAPI process"]
        R["HTTP handlers<br/>body validation and session lookup"]
        W["WebSocket handler<br/>session lookup and subscriptions"]
        BG["BackgroundTasks<br/>process_prompt and planning flow"]
        RAM[("Process memory<br/>sessions, cancellation flags, trackers")]
        OBS["Log monitor and forwarding task"]
    end

    subgraph CLI["Upstream OpenManus · one Python process per launch"]
        ENT["main.py / run_flow.py / run_mcp.py / sandbox_main.py<br/>alternate CLI entry points"]
        AG["Agent loop / planning<br/>Python message memory"]
    end

    subgraph MS["Optional upstream MCP server · separate process"]
        SRV["run_mcp_server.py<br/>registered MCP handlers"]
    end

    subgraph A2A["Optional upstream A2A server · separate process"]
        AR["Starlette A2A handler and executor"]
        AS[("In-memory task store")]
    end

    B -->|"sync HTTP: prompt, status, stop, files"| R
    R -->|"sync HTTP: session ID, result or file"| B
    B -->|"async WebSocket: subscribe by session ID"| W
    W -->|"async WebSocket: status and progress"| B
    R -->|"sync in process: read and update session"| RAM
    R -->|"async after response: prompt and session ID"| BG
    BG -->|"sync in process: status, result, cancel check"| RAM
    RAM -->|"sync in process: snapshot and polling reads"| W
    R -->|"sync filesystem: list and read workspace files"| FS
    BG -->|"sync filesystem: workspace preparation and outputs"| FS
    FS -->|"async monitor: log entries"| OBS
    OBS -->|"async in process: progress and log events"| RAM
    BG -->|"awaited remote calls: plan/model inputs and responses"| EXT
    CFG -->|"sync startup read: model settings"| BG
    T -->|"sync launch: prompt / flags"| ENT
    ENT -->|"awaited in process: run prompt or plan"| AG
    CFG -->|"sync startup read: runtime settings"| AG
    AG -->|"awaited remote calls: model inputs and responses"| EXT
    AG -->|"awaited protocol calls: configured tool requests"| MCP
    AG -->|"remote service boundary: sandbox lifecycle and work"| SB
    MX -->|"awaited protocol calls: registered tooling"| SRV
    AX -->|"awaited HTTP: task messages and status requests"| AR
    AR -->|"sync in process: completed task event and artifact"| AS
    AR -->|"awaited remote calls: model inputs and responses"| EXT
    AR -->|"async HTTP: configured push notification"| PN
```

Sync HTTP means the browser awaits that request's response. Awaited model calls yield the Python event loop, while the active run still depends on the response. Crossing a labeled process box marks a service boundary. The web background task is an in-process handoff. The traced web path shows no broker, independent worker process, chat database, migrations, or external session cache. The optional A2A event queue is supplied by the protocol library. The entry point wires an in-memory task store and push notifier. [Web session globals and task registration](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L32-L143) · [Web run implementation](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L528-L733) · [A2A wiring](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a/app/main.py#L78-L91) · [A2A event write](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a/app/agent_executor.py#L54-L69)

## Component inventory

| Component | Responsibility and entry point | Data it owns or handles | Main dependencies |
| --- | --- | --- | --- |
| Web client | The fork's root route serves the connected static interface. [Root route](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L84-L105) · [Client](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/static/connected_interface.html) | In-page session and display state, progress, displayed files | HTTP chat/status/stop and file reads, WebSocket progress |
| HTTP routes | Validate request model, allocate session, register work, read state, accept stop. [Route registration](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L80-L155) | Live session dictionary, cancellation signal, workspace reference | FastAPI, Pydantic, filesystem, background task registration |
| Progress transport | Accept a socket, deliver snapshot and updates, unregister callbacks on disconnect. [WebSocket](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L157-L312) | Socket-local counters and callback registration | Session dictionary, thinking tracker, log monitor |
| Background execution | Prepare the workspace, wrap model calls for observation, run a planning flow, publish the outcome, clean up. [Processor](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L528-L750) | Task-local plan and intermediate work, session result and generated file references | Planner, agent, model client, local filesystem, log tracking |
| Disk and observability | List workspaces and files, parse logs and relay observed progress. [File routes](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L382-L525) · [Log watcher](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/utils/log_monitor.py) | Workspace artifacts and logs on disk, derived log views in memory | Filesystem, log parser, tracker |
| Upstream CLI and planner | Read a prompt, launch a bounded agent run or planning flow. [Direct CLI](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/main.py) · [Planning CLI](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/run_flow.py) · [Agent base](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/app/agent/base.py#L105-L140) | Python message memory and per-run step count; the planner carries plan state | Configuration, agent and planning classes, model adapter |
| Upstream model adapter | Normalize configured model client calls and token accounting. [LLM adapter](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/app/llm.py#L159-L220) · [Example configuration](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/config/config.example.toml) | Process-local instances and token counters by configuration name | Model provider client, tokenizer, config |
| Upstream MCP surfaces | Launch the MCP-aware CLI or launch the optional server as its own process. [MCP client runner](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/run_mcp.py) · [Server entry point](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/run_mcp_server.py) | Runtime connection and registered handler state | MCP transport and configured service endpoints |
| Upstream A2A service | Serve A2A messages and invoke an agent per execution. The server advertises pushes and disables streaming. [A2A launcher](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a/app/main.py#L24-L28) · [Executor](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a/app/agent_executor.py#L27-L69) | In-memory tasks and completed artifacts, keyed by protocol IDs | Starlette A2A application, SDK event queue and push notifier, agent adapter |
| Upstream sandbox mode | The optional CLI provisions an external sandbox and attempts cleanup before exit. It is separate from the fork's chat path. [Sandbox CLI](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/sandbox_main.py#L14-L29) · [Agent lifecycle](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/app/agent/sandbox_agent.py#L161-L179) | Temporary remote workspace and local service handles | Daytona client, configured agent and model |

## Caller and trust boundaries

- **Browser to FastAPI.** Confirmed in code. The chat surface validates the prompt's shape and tests whether the supplied session ID exists. The inspected HTTP and WebSocket handlers do not bind those sessions to an authenticated user or enforce per-owner authorization. The UUID is a lookup key. File routes have filesystem checks, not chat ownership checks. [HTTP routes](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L108-L155) · [Socket accept and lookup](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L157-L166) · [File handler](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/web/app.py#L495-L525)
- **Python to provider.** Confirmed in code. Model authentication is configured for the service client. It identifies the application to the provider and does not identify a browser user. [Fork client configuration](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/app/llm.py) · [Upstream LLM settings](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/app/llm.py#L170-L220)
- **Local launcher to runtime.** Confirmed in code. The direct CLI accepts a terminal or command-line prompt. Its local operating system account is the execution context. The MCP server is an optional protocol surface and is not a process the web fork starts for these requests. The upstream [A2A package](https://github.com/FoundationAgents/OpenManus/tree/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a) is outside the traced chat paths. [CLI](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/main.py) · [MCP server launcher](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/run_mcp_server.py) · [Web launcher](https://github.com/YunQiAI/OpenManusWeb/blob/3ceaa9182b39bbb9898ddda0a4b1c50c2758ab5f/web_run.py)
- **A2A client to optional service.** The launcher binds locally by default. The inspected launcher supplies no custom authentication layer, and the executor's validation hook returns false, which the caller treats as no validation error. This review did not inspect the installed SDK for additional middleware or controls. [Launcher](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a/app/main.py#L78-L119) · [Executor request check](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a/app/agent_executor.py#L27-L35) · [Validation hook](https://github.com/FoundationAgents/OpenManus/blob/3309bf4e416fb1c74b008f3e86494439a31bad53/protocol/a2a/app/agent_executor.py#L62-L69)
