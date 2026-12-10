# Implementation instructions

Read [state.md](state.md) first in every new implementation session. Use the ledger to find the active ticket in the [implementation plan](implementation-plan.md). Check Git status before editing and preserve existing work.

## Ticket rules

1. Deliver one vertical slice per ticket. A backend ticket proves a behavior through an API or service entry point. A frontend ticket proves a user flow against an existing backend contract.
2. Write each ticket so a fresh agent can implement it without chat history. Include the outcome, entry points, ordered edits, and verification command.
3. Build a few deep modules with small interfaces. Keep policy and storage details behind the module that owns them. Reuse existing seams before adding a module.
4. Give frontend and backend changes separate tickets. List the backend contract ticket as a blocker when a frontend flow depends on it.
5. Before implementing a frontend ticket, open the design spec and its approved reference. Use the written wireframes for the current pass. For a later ticket that requires final reference images, record any missing images in the ledger and obtain them before implementation.
6. List blockers and required spec files on every ticket. Use an explicit `None` for blockers when the ticket can start independently.
7. Start with a scaffold and a clear project structure. In Poseidon, validate the existing boundaries first. Add the smallest necessary scaffold with the first feature that uses it.
8. Define observable acceptance criteria for every ticket. Include a runnable check and its expected result.

## Session handoff

1. Read the active ticket and all required files. Confirm blockers are complete against the ledger and checkout.
2. Mark the ticket `in progress` with a date and session identifier or short label. If another session already owns it, coordinate before editing the same files.
3. Implement one ticket and run its acceptance check. Capture the actual command and result.
4. Update [state.md](state.md) with status, changed files or commit, test evidence, limitations, and the next ready ticket. Use `blocked` with the specific dependency or missing decision, and use `done` once all required checks pass.
