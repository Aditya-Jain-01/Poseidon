# Remaining Poseidon implementation plan

Read [instructions.md](instructions.md) and [state.md](state.md) before opening a ticket. This plan translates roadmap Steps 9–16 into the remaining milestones P06–P13. [Roadmap](superpowers/plans/2026-11-28-agent-orchestration-and-builder.md) · [Delivery spec](remaining/spec.md)

Work in this exact order. Start the next ticket only after the previous ticket's verification and ledger handoff. Each row links to a standalone ticket. Suffixes preserve milestone numbers while separating backend contracts from frontend work.

| Order | Ticket | Track | Blocked by |
| --- | --- | --- | --- |
| 1 | [P06 · Delegate from Poseidon](remaining/tickets/p06.md) | Backend | P05 |
| 2 | [P07 · Hand Knowledge findings to Planner](remaining/tickets/p07.md) | Backend | P06 |
| 3 | [P08 · Approve decisions and reminders](remaining/tickets/p08.md) | Backend | P07 |
| 4 | [P09a · Inspect and stop a run](remaining/tickets/p09a.md) | Backend | P08 |
| 5 | [P09b · Follow team activity in Chat](remaining/tickets/p09b.md) | Frontend | P09a |
| 6 | [P10a · Preview an unsaved agent](remaining/tickets/p10a.md) | Backend | P09b |
| 7 | [P10b · Delegate to enabled custom agents](remaining/tickets/p10b.md) | Backend | P10a |
| 8 | [P11 · Finish the manual Agent Builder](remaining/tickets/p11.md) | Frontend | P10b |
| 9 | [P12a · Generate an editable draft](remaining/tickets/p12a.md) | Backend | P11 |
| 10 | [P12b · Open a chat draft in Agent Builder](remaining/tickets/p12b.md) | Frontend | P12a |
| 11 | [P13 · Evaluate and document the release](remaining/tickets/p13.md) | Verification and docs | P12b, local model and reviewed cases |

P06–P12b are implemented in the handoff checkout. Start from [P13](remaining/tickets/p13.md) after confirming that your checkout contains the post-P06 source and evaluation files. The P04 Atlas smoke and P11 browser-to-provider demo are open. Use the [ledger](state.md) for the latest evidence and blocker status.

## Calendar integrations requested after the original plan

The operator authorized these additions independently of the open P13 evaluation.
All three are complete; their test evidence and limitations are in each ticket.

| Ticket | Scope | Prerequisite |
| --- | --- | --- |
| [P14 · Calendar reading](remaining/tickets/p14.md) | Composio connection and approved event lookup | Operator Google authorization |
| [P15 · Calendar creation](remaining/tickets/p15.md) | Exact-argument approval before timed event creation | P14 |
| [P16 · Calendar management](remaining/tickets/p16.md) | Availability, approved updates and deletion | P14/P15 |

## Implementation workflow

For an implementation session, use the ticket's public test seam for a red and green cycle. Apply Ask Matt's `/implement` when available. Review the final diff against the repository standards and the ticket. Record the actual test output, files or commit, and remaining limitations in `state.md` before starting the following ticket.

Give the implementing agent this prompt: “Read `docs/state.md`, `docs/instructions.md`, and the next ticket only. Open the ticket's required references. Follow its numbered edits in order and run the listed acceptance checks. Record the result in `docs/state.md` and stop after this ticket.” Each ticket identifies the files or symbols to start from and the assertions that gate the handoff.

Use the matching sections of [DESIGN.md](DESIGN.md), [PRODUCT.md](PRODUCT.md), and the [wireframe plan](newfolder/frontend-wireframe-plan.md) for the current frontend pass. The user approved the written wireframes as the working reference and deferred final screen designs. Keep using Poseidon's existing shell and controls.
