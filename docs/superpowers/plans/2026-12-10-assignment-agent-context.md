# Per-assignment agent context implementation plan

**Goal.** Each new **Give task** submission runs with its own copy of the reviewer instructions, allowed source selection, question, and eligible thread history. Two concurrent assignments can use the same saved agent independently.

**Architecture.** The existing route already creates a fresh Brain service for a new assignment. Most of the work here is making the execution inputs explicit and proving isolation under overlap. Keep one Python backend process, the current synchronous HTTP request lifecycle, and the existing SQLite assignment record. Use a small immutable Python object as the per-run agent context. The Brain service continues to select the configured model and validate citations.

**Reference.** Read the [assignment design](../../agent-assignments-plan.md), [assignment route](../../../backend/app/api/assignments.py), [Brain query](../../../backend/app/brain/service.py), and [existing integration test](../../../backend/tests/test_agent_assignments.py). Scope is milestone 1 from the latest review.

## Execution order

Use the `/ask-matt` single-session route, `/implement` with `/tdd`. Verify each slice through the existing assignment endpoint. If the isolation checks already pass against the baseline, record them as characterization tests and use them to protect the refactor. Finish by reviewing the diff against the acceptance criteria and repository conventions.

| Slice | Delivers | Blocked by |
| --- | --- | --- |
| 1. Record reviewer startup failures | An admitted review reaches a visible failed state even if its reviewer cannot start. | None |
| 2. Run independent assignments | The admitted context travels through the normal review path. Overlapping runs, replay, and narrowed source scope are verified through the API. | No product dependency on slice 1. Apply after slice 1 because both edit the same handler and test file. |

## Start here

Run commands from the `Poseidon` repository. The assignment tests use temporary SQLite and vault fixtures and a fake model. The last baseline was 24 passing tests across assignment, definition, adapter, and catalog tests. If Windows denies fixture creation, rerun the same fixture-only command with permission to write to its temporary directory.

```powershell
git status --short
.\venv\Scripts\python.exe -m pytest backend/tests/test_agent_assignments.py backend/tests/test_agent_definitions.py backend/tests/test_agents_adapter.py backend/tests/test_tool_catalog.py -q -p no:cacheprovider
```

Edit these three files only:

| File | Responsibility |
| --- | --- |
| `backend/app/agents/assignment_context.py` | New per-assignment value and adapter to the existing Brain query. |
| `backend/app/api/assignments.py` | Admit the request, construct the context, call the runner, and persist the outcome. |
| `backend/tests/test_agent_assignments.py` | Test constructor failure, overlapping requests, source scope, and replay through the API. |

Preserve the working tree's frontend edits and use the HTTP endpoint for verification. The current checkout has local edits to the frontend and may lack the **Give task** screen.

## 1. Record reviewer startup failures

- [ ] Add `test_assignment_service_construction_failure_is_saved`. Reuse or extract the existing synthetic vault and note setup. Patch `assignments.BrainService` with a function that raises `RuntimeError("fixture setup failed")`. Use the same loopback client as the existing test and pass `raise_server_exceptions=False` to `TestClient`. POST a valid payload and assert HTTP 502. GET its thread and assert one item with the same ID, status `failed`, and `result is None`.
- [ ] Run `.\venv\Scripts\python.exe -m pytest backend/tests/test_agent_assignments.py::test_assignment_service_construction_failure_is_saved -q -p no:cacheprovider`. Expect the current route to return 500 because construction sits outside the protected block.
- [ ] In `start_assignment`, initialize `result, status = None, "failed"` immediately after admission. Move `BrainService(...)` inside the existing `try` and its `async with timeout(75)` block. Keep the current query, exception handlers, and final SQLite update. Set `status = "completed"` only after the timed block succeeds.
- [ ] Rerun the assignment test file. The new failure test and existing review test must both pass before proceeding.

## 2. Run independent assignments

### Pin the existing endpoint behavior

- [ ] Add `test_overlapping_assignments_keep_context_and_deduplicate_replay` as an async pytest test. Use `httpx.AsyncClient` with `httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))` and base URL `http://testserver`. Reuse the existing fake completion response format and synthetic indexing setup. Give `local_owner` two sources, `alpha` and `beta`, with distinct text. Create distinct thread and request UUIDs.
- [ ] Seed each thread by submitting a completed review of its own note. Then start follow-up A with `asyncio.create_task`, and have fake completion capture the final message payload and signal an `asyncio.Event`. While A is waiting on a release event, set the fake profile's personality and revision to new values and submit B. Wait for B to enter fake completion. Use separate arrival and release events per follow-up. Bound waits with `asyncio.wait_for` and release or cancel outstanding tasks in `finally`.
- [ ] Replay A's exact POST while A and B are waiting. Assert HTTP 200, A's ID, `running`, and exactly one model invocation for A. Replay A's ID with a different question and assert 409. Release B, await its completed response, then release A and await its response. Replaying A again returns its completed result and leaves the call count unchanged.
- [ ] Assert A and B each receive only their own excerpt source IDs, their own thread's seeded question in `prior_questions`, and their admitted instructions in `review_style`. Make the fake answers distinct and return citation `[1]` for each. GET each thread and assert that the follow-up row's answer and citation source ID match the corresponding request. Query the temporary SQLite rows and check A and B retained their respective revisions.
- [ ] Add `test_follow_up_excludes_prior_question_with_broader_scope`. In one thread, complete a question over both `alpha` and `beta`, then submit a follow-up over `alpha` only. Assert the follow-up's model payload excludes the earlier question and includes only `alpha` excerpts. Run the assignment test file before editing production code for this slice.

### Capture and run one authorized context

- [ ] Add a frozen dataclass named `AssignmentContext` in `backend/app/agents/assignment_context.py`. Fields are `request_id`, `thread_id`, `owner_id`, `agent_id`, `revision`, `instructions`, and `question` as strings, plus `source_ids` and `prior_questions` as tuples of strings. The constructor is the factory for this first version. It needs no registry or global instance cache.
- [ ] In `start_assignment`, construct the context inside the existing admission transaction, after identity, grants, request replay, and history checks. Snapshot instructions from the authorized profile and copy the sorted, deduplicated source IDs. Keep the exact history rule: inspect the three most recent completed assignments for the same owner, agent, and thread, retain those whose entire scope is selected now, and pass their questions oldest first.
- [ ] Use the context fields for both the existing running-row insert and execution. Commit the insert before awaiting the model. An exact replay still returns the existing record, a conflicting request ID still returns 409, and disallowed sources still return 403 before model execution.
- [ ] Change the history comprehension from a list of question dictionaries to a tuple of question strings. Keep its existing SELECT, order, and scope filter. Construct the context with named arguments, using `tuple(sorted(selected))` for `source_ids`. For the insert, use `json.dumps(context.source_ids)` so the stored scope remains a JSON array. Keep the existing replay check before context construction.
- [ ] In the new module, add `async def run_assignment(context: AssignmentContext, brain: BrainService) -> dict`. Call `brain.query(context.owner_id, context.question, source_ids=list(context.source_ids), agent_id=context.agent_id, instructions=context.instructions, history=[{"question": question} for question in context.prior_questions])`. The revision records the admitted profile version. Model resolution continues at query time under the existing local/remote policy.
- [ ] Replace the direct query inside the timed block with `await run_assignment(context, brain)`. Keep the existing 409 for `BrainUnavailable`, 502 for other exceptions, final update in `finally`, and fresh grant check before returning. Use `context.request_id` for the final update and lookup.

### Verify and review

- [ ] Run the four-file baseline command again. Record the pass count and inspect `git diff --check` plus `git status --short`. Confirm the new tests use fixtures and no live provider. Do not claim a manual frontend check unless the assignment screen was available and exercised.

**Completion boundary.** This delivers one temporary reviewer context per user-assigned task. Existing profiles, assignment IDs, frontend actions, and stored records remain compatible. Supervisor-selected workers, durable background execution, and checkpoint resume belong to the later delegation milestone.
