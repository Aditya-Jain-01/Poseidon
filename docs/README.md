# Poseidon teammate handoff

**Start with [state.md](state.md).** It records the checkout baseline, open release checks and proposed work. Then read [instructions.md](instructions.md) and open the ticket assigned to you.

## Bring the checkout and handoff together

1. Get the continuation branch or equivalent source snapshot from the maintainer. The checkpoint in the ledger identifies which features depend on local work beyond the baseline commit.
2. Open the ledger from the checkout. If you received the documentation archive separately, extract it into the repository root after reconciling any existing ledger entries.
3. Run `git status --short --branch` and `git log -5 --oneline`. Before taking P13, confirm that the source handoff includes the tracked edits and new files. Check for `backend/app/orchestration/actions.py`, `backend/app/orchestration/preview.py`, `backend/evals/orchestration-candidates.jsonl`, `frontend/src/components/AgentView/AgentEditor.jsx`, and `memory-store/agents/planner.soul.md` as quick indicators.
4. Follow the root [README](../README.md) for Windows setup and startup. Create local configuration from [.env.example](../.env.example). Use fixture data for verification and enable team mode only for its smoke test.

## Find the right document

| Work | Open |
| --- | --- |
| Resume release verification | [P13 ticket](remaining/tickets/p13.md) and [evaluation commands](../backend/evals/README.md) |
| Set up or test Google Calendar | [Setup and usage](../README.md#google-calendar-through-composio), [P16 implementation and test evidence](remaining/tickets/p16.md) |
| Find a milestone or acceptance check | [Implementation plan](implementation-plan.md) and [delivery spec](remaining/spec.md) |
| Understand the runtime | [Architecture guide](architecture-guide.md) and [LangGraph and agent review](langgraph-agent-review.md) |
| Review engineering risks or pick an approved hardening ticket | [Engineering audit](engineering-audit.md), [backend hardening plan](backend-hardening-plan.md), [improvement roadmap](improvement-roadmap.md) and [decision review](adr/backend-audit.md) |
| Change an approved frontend flow | [Product spec](PRODUCT.md), [design spec](DESIGN.md) and [written wireframes](newfolder/frontend-wireframe-plan.md) |
| Revisit earlier designs | [Team roadmap](superpowers/plans/2026-11-28-agent-orchestration-and-builder.md) and [OpenManus reference](openmanus-reference/README.md) are background. Use the ledger and current tickets to determine what to implement. |

Markdown is the editable source for audit and architecture changes. The HTML companions are reading copies of earlier audit work.

For a new agent session, use this prompt:

> Read docs/state.md first, then docs/instructions.md and the assigned ticket. Verify the checkout has that ticket's prerequisites. Run its acceptance checks and record the command, outcome, remaining blockers and next step in docs/state.md.
