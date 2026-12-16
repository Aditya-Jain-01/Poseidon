# Poseidon

Poseidon is a local-first personal AI assistant built to do more than answer questions. It keeps useful context across conversations, can work with local notes, reminders, contacts, and calendar records, and asks for approval before sensitive changes. A React interface exposes conversations, agents, memory, and run history.

The backend uses FastAPI, LangGraph, and SQLite. The frontend uses React and Vite. Inference runs through a configurable OpenAI-compatible endpoint, including a local Ollama server.

## What works today

- **Conversation and memory.** Recent turns, retrieved episodes, stored facts, and procedural skill files provide context for replies. Episodes and facts are stored in SQLite; semantic search uses FTS5, and episodic retrieval uses embeddings.
- **Tool use with review.** The agent can read local notes, reminders, contacts, and calendar events. Creating or deleting some records requires operator approval. Tool policy checks arguments, permissions, risk, and per-turn limits before execution.
- **Durable runs.** LangGraph checkpoints and SQLite approval records allow paused work to resume after a restart. Trajectories and audit events show what happened during a run.
- **Agent configuration.** Agent definitions include personas, allowed tools, routing signals, and model settings. The web interface includes an Agents view.
- **Brain.** A local Obsidian-compatible vault stores raw Markdown or text notes and generated topic pages. Poseidon can scan sources, show a source-to-topic graph, answer questions with source excerpts, and check for stale or broken links.
- **Telegram.** An allowlisted bot can handle conversations and Brain commands through polling or a webhook. Update receipts support retries and duplicate detection.

Poseidon runs as a personal deployment. The built-in calendar is a **local record store**. An optional Composio connector reads and creates Google Calendar events after approval; Meet, WhatsApp, coding sandboxes, and external coding agents are not integrated.

## How a request moves through the system

```mermaid
flowchart LR
    A[Web, API, or Telegram] --> B[Identity and agent routing]
    B --> C[Memory retrieval]
    C --> D[LangGraph run]
    D <--> E[Configured model]
    D --> F[Tool policy]
    F -->|Allowed| G[Local tool]
    F -->|Approval required| H[Operator review]
    H -->|Approved| G
    G --> D
    D --> I[Reply and run records]
    C --- J[(SQLite)]
    D --- J
    I --- J
```

The runtime has explicit limits on model iterations and tool calls. Approval and checkpoint state live in SQLite. Browser chat history is stored separately in `localStorage`.

| Memory layer | Storage | Use |
| --- | --- | --- |
| Working | Current session | Recent messages |
| Episodic | SQLite and embeddings | Relevant past conversations |
| Semantic | SQLite FTS5 | Facts and preferences |
| Procedural | `*.SKILL.md` files | Reusable instructions |

Brain is a separate, source-backed knowledge view. It scans `.md` and `.txt` files, embeds short passages locally, and combines vector similarity with SQLite FTS5 search. Answers use retrieved passages with source citations. Brain checks for changed notes before answering. It does not parse PDFs.

## Run locally

Requirements: Python 3.11+, Node.js 20.19+ (20.x) or 22.12+, npm, and internet access for initial setup. From PowerShell in the repository root, run `powershell -ExecutionPolicy Bypass -File .\setup.ps1` once. It installs Python and frontend dependencies, downloads the shared embedding model, checks it works offline, and creates `.env` if missing. Subsequent starts use the saved model without internet. The script reuses an existing `.venv` or `venv` environment and leaves an existing `.env` untouched.

1. Copy the example environment file and configure a model:

   ```powershell
   Copy-Item .env.example .env
   ```

   The example configuration uses a hosted NVIDIA endpoint and requires `NVIDIA_API_KEY`. For a local Ollama model that you have already pulled, set these values in `.env`:

   ```dotenv
   POSEIDON_BASE_URL=http://localhost:11434/v1
   POSEIDON_MODEL=llama3.2
   POSEIDON_API_KEY=ollama
   ```

2. Start the backend using the environment reported by setup (`.venv` in this example):

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --env-file .env --reload --host 127.0.0.1 --port 8000
   ```

   Check `http://127.0.0.1:8000/health`. FastAPI documentation is at `http://127.0.0.1:8000/docs`.

3. In a second terminal, start the frontend:

   ```powershell
   Set-Location frontend
   npm run dev
   ```

   Open `http://localhost:5173`. Vite proxies API requests to port 8000.

### Brain and Obsidian

The backend creates `memory-store/brain/raw` and `memory-store/brain/wiki` on first start. Open `memory-store/brain` as an Obsidian vault, add `.md` or `.txt` files to `raw/`, then use **Scan raw sources** in the Brain view. Poseidon writes topic pages to `wiki/` and leaves source files intact. Vault contents are ignored by Git.

For a populated example graph, run `venv\Scripts\python.exe backend/scripts/seed_demo_brain.py` from the repository root, then scan raw sources. The [fictional demo notes](backend/examples/brain/README.md) are kept in the repo; the command copies only missing notes into the local vault.

The Brain view also accepts pasted sources, answers questions from matching evidence, and reports missing or changed sources. By default, Brain model operations require a local model. Set `POSEIDON_BRAIN_ALLOW_REMOTE_MODEL=true` only if you want to send vault text to the configured remote provider. Use `POSEIDON_BRAIN_VAULT_PATH` to point at a different local vault.

Brain answers use retrieval-augmented generation: a local passage index finds relevant text, then the configured answer model receives those passages. Ask a question to refresh changed raw notes automatically; use **Scan raw sources** to update the graph without asking a question. Existing vaults get embeddings on the first scan or query after upgrading.

The default embedding model is `all-MiniLM-L6-v2` (384 dimensions). `setup.ps1` downloads and checks it during initial setup. Brain and episodic memory share one embedding implementation and one model instance per backend process. Normal use loads local files only and reports missing models; it never substitutes fake vectors. Facts continue to use SQLite FTS5 with BM25 ranking. Embedding inference stays local; the answer model follows the separate `POSEIDON_BRAIN_ALLOW_REMOTE_MODEL` setting. Changing `POSEIDON_EMBEDDING_MODEL` or `POSEIDON_EMBEDDING_DIM` rebuilds passage vectors on the next scan.

### Telegram

Set `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_IDS`, and `TELEGRAM_POLLING_ENABLED=true` in `.env`, then restart the backend. An empty allowlist denies all senders. Telegram supports `/brain add Title | source text`, `/brain ask question`, `/brain scan`, and `/brain lint`. Webhook use additionally requires `TELEGRAM_WEBHOOK_SECRET`.

## Google Calendar through Composio

Keep `COMPOSIO_API_KEY` in the root `.env`, then run:

```powershell
.\.venv\Scripts\python.exe backend/scripts/composio_calendar_setup.py --connect
```

Open the printed link and authorize Google Calendar. For a new auth config, setup requests
`calendar.events.readonly` by default. If Google's managed app blocks that custom scope,
run the same command with `--standard-scopes` only after agreeing to Composio's
broader standard Google Calendar permissions. New connections allow only reading
events until creation is explicitly enabled as described below.
Setup saves the connected account ID and Composio user ID
in `.env`, and keeps Google credentials at Composio. Restart the backend after
connecting. Check with `--status` or `GET /settings/integrations/google-calendar`.
The status endpoint checks account ownership, toolkit and active authorization;
a successful chat lookup additionally verifies event access.

In the Agents editor, grant Poseidon **Read Google Calendar**. Ask, for example:
“Read my Google Calendar for December 14, 2026 in Asia/Kolkata, from midnight to
midnight the next day.” Approve the displayed lookup in chat. The model must use
timezone-qualified timestamps; the connector reads only the configured primary
calendar, at most 20 events in a window up to 31 days. A truncated result says so;
narrow the window for more detail. Automatic sync is not implemented.
Previews cannot contact Google Calendar.

To enable creation on an account with Google Calendar write permission, run
`.venv/Scripts/python.exe backend/scripts/composio_calendar_setup.py --enable-create`
and grant the agent **Create Google Calendar event**. Restart after code updates.
Creation requires a title, start and end with explicit timezone offsets, and
approval of those exact arguments in chat. The initial implementation supports
single timed events on the primary calendar, up to seven days long, without
attendees, invitations or Meet links. Declining approval makes no remote call.
The runtime does not automatically repeat a timed-out or unconfirmed creation;
check the calendar before submitting another request to avoid duplicates.

For updates, deletion, and availability, run:

```powershell
.\.venv\Scripts\python.exe backend/scripts/composio_calendar_setup.py --enable-management
```

This enables only the six reviewed Composio actions needed for listing, creation,
event verification, updates, deletion, and free/busy. It requires an existing
connection with standard Calendar permissions. Grant Poseidon **Update Google
Calendar event**, **Delete Google Calendar event**, and **Check Google Calendar
availability** in the Agents editor, then restart after code updates.

- **Availability:** ask “Find 30-minute free slots tomorrow between 9 AM and
  5 PM IST.” Approve the lookup. Results use Google's free/busy data, check only
  your primary calendar, and return free intervals within your requested window.
  Other calendars and working hours outside that window are not considered.
- **Update:** first look up the event, then ask to rename or reschedule it.
  The approval includes the exact event ID, current title/times, and requested
  changes. Rescheduling requires both new start and end times.
- **Delete:** first look up the event, then approve deletion of that exact event.
  Both update and delete re-fetch and compare the current title/times before
  writing; changed details require a new lookup and approval.

Updates and deletion currently support only your own standalone timed events
without guests. Recurring, all-day, special event types, and invited events are
rejected. Updates preserve fields outside title and time, and request no guest
notifications. Changes are not automatically retried after an uncertain result.
The pre-write lookup detects stale title/time details but is not an atomic
version lock; avoid concurrent edits in Google Calendar while approving a change.
Availability is a snapshot, not a reservation, and returns at most 100 busy/free
intervals with an explicit truncation flag.

Qwen can keep running locally through Ollama. Calendar tool arguments and results
travel through Composio over the internet; results are passed back to the configured
answer model. External results retain the runtime's taint handling and each lookup
requires approval. Arbitrary MCP/plugin execution remains disabled. The adapter
uses the existing HTTP client dependency with the reviewed toolkit version pinned
by `COMPOSIO_GOOGLE_CALENDAR_VERSION`.

Reference: [Composio Google Calendar toolkit](https://docs.composio.dev/toolkits/googlecalendar).

## Repository map

```text
backend/app/
  agents/       Agent definitions, routing, and providers
  api/          HTTP endpoints
  brain/        Local source ingestion and topic wiki
  channels/     Telegram adapter
  memory/       Retrieval, storage, and consolidation
  runtime/      Conversation graph, checkpoints, and approvals
  security/     Identity, risk checks, redaction, and audit
  storage/      SQLite migrations and repositories
  tools/        Policy, execution, and built-in handlers
backend/tests/  Backend tests
frontend/src/   React application and frontend tests
memory-store/   Local agent files and runtime data
```

Runtime paths, model settings, limits, and channel options are documented in [.env.example](.env.example). Keep credentials in `.env` or environment variables; `.env` is not committed.

## Verify

From the repository root, with the Python environment active:

```powershell
python -m pytest backend\tests -q
```

From `frontend/`:

```powershell
npm run lint
npm test
npm run build
```

## Evaluations

The [evaluation runner](backend/evals/README.md) scores recorded responses with deterministic checks for answer content, citations, approvals, and agent routing. An optional LLM judge scores answer quality against reviewed references. The [wrong-citation demo](backend/evals/DEMO.md) shows a caught failure and judge decision. The bundled dataset is synthetic, and the [25-case review queue](backend/evals/REVIEW.md) still needs reviewed references and captured responses; neither is a measurement of Poseidon's accuracy on real user tasks.

## Current boundaries

Built-in tools run in the backend process with validation and timeouts. They are **not isolated sandboxes**. Registered MCP handlers remain unavailable for execution until an isolation boundary is added. The approval workflow, rate limits, redaction, and prompt-risk checks reduce risk but cannot guarantee that every unsafe input is detected. Remote operator access requires a bearer token and explicit CORS origins; Poseidon is not a multi-user account system.
