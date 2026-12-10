# Poseidon implementation ledger

**Read this first before implementing.** Then read [instructions.md](instructions.md) and the selected ticket in [implementation-plan.md](implementation-plan.md). Check the current branch and worktree before relying on recorded commits.

## Current handoff

- **Source snapshot (2026-12-10):** `main` at `fbc9b91`, also present on the local `origin/main` ref. P07–P12b and P13 tooling are in the working tree, including untracked source files, synthetic evaluation cases and the Planner profile. Obtain that source before continuing on another machine. [Handoff checklist](README.md)
- **Resume here:** [P13 release evaluation](remaining/tickets/p13.md). Review the 20 candidate cases and record reviewers before local capture. The last Ollama check was unavailable. Verify local model availability on the receiving machine.
- **Live verification:** Complete the P04 Atlas smoke and P11 browser-to-provider demo alongside P13. The last full recorded checkpoint passed 254 backend tests, 33 frontend tests and the frontend build. The subsequent LangGraph review passed 56 focused backend tests and reproduced the two-call terminal-state issue with an isolated probe. [Runtime review](langgraph-agent-review.md)
- **Backend hardening:** Proposed and awaiting ticket approval. The first recommendation from the focused review is to close stopped tool batches consistently. Preserve the four-layer memory design. [Hardening plan](backend-hardening-plan.md)
- **Frontend reference:** The previous Give Task frontend was removed in `a2474ef`. The assignment API remains available. The approved written wireframes cover current UI work while final screen designs are deferred.

## Status

| Ticket | State | Evidence or dependency |
| --- | --- | --- |
| P00 · Existing scaffold | Done | Existing FastAPI routes, graph, SQLite migrations, React client, and test harness establish the project boundaries. |
| P01 · Save and enable agent drafts | Done | `2b3b88e`. 17 focused backend tests passed with simulated provider responses. |
| P02 · Enforce runtime grants | Done | `c8d7838`. 225 backend tests passed, including worker write denial and grant revocation after a checkpoint. |
| P03 · Scoped evidence retrieval | Done | 227 backend tests passed, including owner and grant isolation, task scope, revoked access, and unavailable Brain indexing. |
| P04 · Run Knowledge directly | Implemented, live check pending | 231 backend tests passed. Ollama was unreachable at `127.0.0.1:11434`. |
| P05 · Persist, bound, and resume worker tasks | Done | 238 backend tests passed. SQLite recovery, persisted budgets, cancellation, idempotent delivery, and grant rechecks verified with fixtures. |
| P06 · Delegate from Poseidon over HTTP | Done | 241 backend tests passed, including startup recovery, HTTP replay and ownership, cited delegation, and invalid targets. |
| P07 · Hand Knowledge findings to Planner | Done | 8 focused planning, recovery, and HTTP tests passed. |
| P08 · Approve and record actions | Done | 249 backend tests passed, including approval replay, cancellation, revocation, expiry, and binding. |
| P09a · Inspect and stop a team run | Done | 12 focused API, recovery, and approval tests passed. |
| P09b · Follow team activity in Chat | Done | 30 frontend tests and the build passed. Also passed 2 focused backend team API tests. |
| P10a · Preview an unsaved agent | Done | 31 focused preview, retrieval, agent API, and runtime tests passed. |
| P10b · Delegate to enabled custom agents | Done | 8 focused HTTP, preview, and persistence tests passed. |
| P11 Manual Agent Builder | Implemented, live demo pending | Agents and Settings share the editor. Frontend tests and build passed. |
| P12a Draft generation | Done | 12 focused backend tests with scripted model responses. |
| P12b Chat draft handoff | Done | Frontend tests cover retry, focus, cancel, and explicit save. |
| P13 Release evaluation | Live gate open | Start with human review of the 20 cases. The last check could not reach Ollama at 127.0.0.1:11434. |

Status describes the inspected working tree. Use the source snapshot above to establish what can be recovered from Git.

Related work: `3e2b9c8` isolated Brain assignment context and saved reviewer startup failures. The earlier full backend run passed 221 tests. `27999b6` restored the Create Agent button and passed its focused frontend test.

## Session log

Add one entry at the end of a session with the date, ticket, status, changed files or commit, command and result, remaining limitations, and next ticket.

- 2026-12-10 · Ledger initialized from Git and prior test results. Next ticket is P03.
- 2026-12-10 · P03 done. Added `backend/app/tools/builtins/knowledge.py`, threaded trusted retrieval scope through graph and tool execution, and added `backend/tests/test_knowledge_retrieval.py`. Ran `.\venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider` from Poseidon. 227 passed. Retrieval used disposable fixtures and simulated embeddings. Next ticket is P04.
- 2026-12-10 · P04 implementation verified with scripted model responses. Added `backend/app/orchestration/worker.py`, result contracts, the Knowledge profile, and `backend/tests/test_knowledge_worker.py`. Ran `.\venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider` from Poseidon. 231 passed. The isolated Atlas tests cover conflicts, invalid citations, revoked access, overlap, and no user-memory writes. Live Atlas verification remains pending because no local Ollama listener was reachable.
- 2026-12-10 · P05 done. Added `backend/app/orchestration/store.py`, `service.py`, migration 11, and graph budget reservations. Ran `.\venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider` from Poseidon. 238 passed. Recovery was tested with disposable SQLite and scripted models. The internal service resumes an interrupted claim after its lease expires. P06 owns HTTP admission and startup recovery scheduling.
- 2026-12-10 · Planned the remaining milestones in `docs/implementation-plan.md` and `docs/remaining/`. P06 is ready. Collect the listed screen images before the corresponding frontend tickets and close the live Atlas check before release verification.
- 2026-12-10 · P06 in progress. Added migration 12 and transactional root admission with source-scoped replay and one active run per conversation. Ran `.\venv\Scripts\python.exe -m pytest backend/tests/test_team_admission.py backend/tests/test_team_store.py backend/tests/test_team_recovery.py -q -p no:cacheprovider`; 8 passed. HTTP endpoints, supervisor execution, startup recovery, and the P06 end-to-end gate remain.
- 2026-12-10 · Added initial team POST/GET routes and opt-in flag; supervisor and lifespan runner are still missing. The focused test run failed and its global fixture detected changes to the real memory-store during the run. Investigate the owner-data change before repeating tests. P06 remains in progress.
- 2026-12-10 · P06 done. Added the supervisor and startup recovery in `backend/app/orchestration/supervisor.py`, connected the app lifespan and team routes, and verified real HTTP delegation with scripted model responses. Ran `.\venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider --tb=short`; 241 passed, including the owner-data invariance check. The Atlas integration fixture uses a conversation recorder because its fake Brain embeddings have a different dimension from conversation memory. P07 is ready. Live model verification is still open.
- 2026-12-10 · P07 done. Added Planner, same-root Knowledge dependencies, evidence validation, and the Planner profile. Ran `.\venv\Scripts\python.exe -m pytest backend/tests/test_team_planning.py backend/tests/test_team_recovery.py backend/tests/test_team_api.py -q -p no:cacheprovider --tb=short`; 8 passed.
- 2026-12-10 · P08 done. Added team proposal approvals and atomic note/reminder effects with receipts. Ran `.\venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider --tb=short`; 249 passed.
- 2026-12-10 · P09a done. Added migration 13, durable child activity fields, and the owner-checked cancellation endpoint. Ran `.\venv\Scripts\python.exe -m pytest backend/tests/test_team_api.py backend/tests/test_team_recovery.py backend/tests/test_team_approvals.py -q -p no:cacheprovider --tb=short`; 12 passed. P09b is blocked on its screen references. Live Atlas remains a separate release gate.
- 2026-12-10 · P09b done using the approved written wireframes. Added Team controls, session restoration, polling, and activity in the existing inspector. `npm --prefix frontend test` passed 30 tests and `npm --prefix frontend run build` passed. `.\venv\Scripts\python.exe -m pytest backend/tests/test_team_api.py -q -p no:cacheprovider --tb=short` passed 2 tests. The tests exercised the UI with scripted responses. Final visual design and the live Atlas check are deferred. P10a is ready.
- 2026-12-10 · P10a done. Added `POST /agents/test` and a bounded preview runner with transient checkpoints. Ran `.\venv\Scripts\python.exe -m pytest backend/tests/test_agent_preview.py backend/tests/test_knowledge_retrieval.py backend/tests/test_agents_adapter.py backend/tests/test_durable_runtime.py -q -p no:cacheprovider --tb=short`; 31 passed. Tests used scripted models and verified ownership, blocked writes, unchanged profiles/history, and source changes. P10b is ready.

- 2026-12-10 ? P10b done. Ran the focused test_team_api, test_agent_preview, and test_team_store suites with pytest; 8 passed. HTTP tests verified Study Coach dispatch, denied writes, and rejection after opt-out, disable, or deletion. P11 is in progress.

- 2026-12-10 ? P11 implemented with written wireframes. AgentView and AgentBuilder tests passed (2), and the frontend build passed. Team HTTP dispatch was verified in P10b with a scripted provider. Live browser-to-provider demo remains open. P12a is in progress.

- 2026-12-10 ? P12a done. Ran the focused test_agent_draft, test_agent_definitions, and test_agent_preview suites; 12 passed on rerun with no owner-store change. The first run reported a store change while local checkpoint sidecar timestamps changed. The model was scripted. P12b is in progress.

- 2026-12-10 ? P12b done. AgentDraftFromChat.test.jsx and AgentBuilder passed. Full frontend suite passed 33 tests and `npm --prefix frontend run build` passed. Written wireframes were used.

- 2026-12-10 ? P13 partially implemented. Added 20 unreviewed cases in backend/evals/orchestration-candidates.jsonl, recorded mode scoring, and reproduction instructions. Full backend command `.\venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider --tb=short` passed 253 tests. Starter eval passed 5 synthetic cases. A separate synthetic rubric check detected foreign citations and unexpected effects. Candidate scoring rejected missing reviewers as intended. Live capture, browser-to-provider demo, provider measurements, and Atlas restart/reminder smoke remain open.

- 2026-12-10 / P13 follow-up. Added capture classification, local measurement validation, and five paired direct/team scenarios. The full backend command passed 254 tests on rerun. The initial run tripped the real-store hash guard; the rerun passed with the guard enabled. Frontend suite passed 33 tests and production build passed. Starter evaluator passed five synthetic cases, and unreviewed candidates were rejected as expected. The sandboxed Ollama request was unavailable; an outside-sandbox check was declined. Human review, local model capture, and live Atlas smoke remain open. See backend/evals/README.md for the capture format and command.
