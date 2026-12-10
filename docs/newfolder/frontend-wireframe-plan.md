# Poseidon frontend wireframe plan

This plan uses the December 8 [team spec](team-spec.md), the December 9 [assignment plan](agent-assignments-plan.md), and the current [design guide](../DESIGN.md). The assignment plan updates the handoff where they describe different implementation states. Saving screenshots and video links comes from the feature discussion. Its interactions below are proposals.

## Prototype structure

Use a desktop web app with low fidelity components, sample data, and the existing Poseidon shell. Give every tab a clickable frame and connect the main journeys. Use the same sidebar and conversational layout everywhere. Include a narrow view with navigation, evidence, and activity in dismissible panels. Use the existing light and dark tokens for instructional examples, visible keyboard focus, and text labels for status.

| Frame | Layout and controls | States to show |
| --- | --- | --- |
| Shell and navigation | Poseidon returns to Chat. New Session, conversation search and history, Agents, Brain, Gateway, and More with Settings and appearance. Sidebar can collapse, expand, and resize. Session menus offer rename and delete. | No history, no search results, active conversation, rename, delete confirmation, narrow sidebar overlay. |
| Chat | Empty welcome, then transcript above the existing composer. Show model, commands, send and stop, and Jump to latest. Open an optional inspector for a run. | Empty session, draft, sending, streaming, stopped, recoverable error, approval, receipt. |
| Chat capture | Paste a YouTube or Reel link or attach a screenshot. Preview the item and offer Save to Brain. Optional “Why I saved this” text stays beside the item. After saving, show the original, a short summary when content is available, and Open in Brain. | Attachment preview and removal, saving, saved and summarizing, saved with summary, duplicate, saved with source unavailable, failed save and retry. Keep the original when summarization fails. |
| Agents | List personas and show the selected persona’s purpose, availability, latest assignment, and Give task or Try first task. Offer direct chat, Create, and Configure. | Empty list, enabled or disabled profile, waiting decision, recent assignment, unavailable model. |
| Agent editor | Name, purpose, instructions, model, provider test, tools with availability labels, knowledge access, and save. Add planned preview, duplication, draft, and delegation controls with clear availability. | New and existing profiles, validation, stale revision, failed connection, disabled draft, save success, agent limit. |
| Assignment thread | Agent name, existing transcript and composer, Sources near composer, and Activity panel. Follow-ups stay in the selected thread. Show previous assignments from the agent profile. | First task, draft, no selected sources, queued, running, completed, permission changed, model unavailable, interrupted, retry, canceled. Show only actions supported for each stage. |
| Source picker and citations | Pick from granted notes, display selection, apply or cancel. Review findings link to supporting passages and show both sides of a conflict. Label changed evidence. | Empty eligible list, no matching evidence, changed or revoked access, available passage, changed cited version. Hide inaccessible titles and excerpts. |
| Assignment activity and decision | Expand worker entries to see progress, consulted sources and outcomes. Show a planned reminder proposal with exact text, target, time and timezone. Return the decision and execution receipt to the thread. | Worker queued, running or finished, interrupted, planned retry/resume/cancel, waiting approval, approved, declined, edited proposal awaiting a new decision, action failure. |
| Repeat and routines | Planned Run again from a completed review. Compare newly opened, resolved, and uncertain items. Save as routine opens scope, cadence, timezone, and notifications. List the last outcome, next run, and Pause. | New schedule, active, paused, next run, missed run with one catch-up review, delivered update, approval required. |
| Brain workspace | Keep Add a source, Ask your Brain, graph, topics and topic detail. Source citations open linked excerpts. Show scan and health information near Brain tools. | Empty vault, indexing, ready, scan error, question loading, grounded answer, no usable evidence, topic with sources and links, graph source selection. |
| Brain saved items | Proposed Saved view inside Brain. List captures by title, type, capture date and processing status. Open a note with original link or screenshot, summary, user’s reason, and related topics. Use a search field and type filter. | First save, populated list, no matching items, source still processing, inaccessible link, summary unavailable, original available, linked topic. |
| Gateway · All Channels | Connection status, model routes, ledger counts, search, refresh, and event table. Detail exposes identifiers and trajectory where available. | Connected, disconnected, loading, idle, no matches, failed refresh, event with or without a linked run. |
| Gateway · Web / CLI | Reuse the ledger with Web / CLI selected. Keep channel selection and search obvious. | Events, no matches, disconnected, linked run. |
| Gateway · Telegram | Reuse the ledger with Telegram selected and show its own connection state. | Unconfigured, disconnected, configured, events, no matches. |
| Settings · Models | Dialog section list and runtime summary. Show provider, route/model, configuration, and connection feedback. Link from Chat or Gateway into this tab. | Loading, valid local route, configured remote route, missing settings, failed connection, save feedback. |
| Settings · Memory | Show memory configuration, consolidation, fact search, and skills table with their actual controls. | Loading, empty tables, filtered results, consolidation running or done, recoverable error. |
| Settings · Security | Show tool permissions and approval requirements. Keep the effect of a change legible. | Loading, available and unavailable actions, save feedback, failed save. |
| Run inspector | Optional right panel with run status, ordered events, and expandable outputs. Open from Chat or a Gateway event. | No run, loading, running, waiting for approval, complete, failed, truncated output expanded. |

## Prototype journeys and acceptance checks

1. **Capture three kinds of source.** In Chat, save a screenshot, a YouTube link, and a Reel. Open each from the receipt in Brain. Include a fully summarized example and a source that can only be saved. A summary should identify the available evidence, such as screenshot text or a video transcript. The user can finish saving without filling in a reason or choosing a topic. Demonstrate how a saved item could surface in a related Brain answer with a link to the original.
2. **Review Atlas.** Open Agents, select Project Reviewer, and choose Give task. Select eligible notes and submit. Open two supporting passages, see both sides of a conflict, reopen the saved assignment, and ask a follow-up. Include no-source, no-evidence, and grant-change examples. A follow-up after switching agent cards still uses the original thread.
3. **Recover an assignment.** Open Activity from an interrupted assignment and follow its available recovery action. Show the interrupted state before recovery and the resulting status afterwards. Include a completed worker result to preview reuse after restart.
4. **Make a decision and repeat a review.** In the planned flow, inspect a reminder before approval, show the receipt after approval and the preserved review after decline, then run the review again. Show changes in the second review and the routine setup, pause, and catch-up states.
5. **Trace a runtime issue.** Open Gateway, switch among all three tabs, search, open a run, and use the Models link to open the intended Settings tab. Review Memory and Security independently. Closing Settings or the inspector restores focus to its trigger.
6. **Check keyboard and narrow layout.** Navigate between tabs and activate controls with the keyboard. Use Escape for panels and dialogs, return focus to triggers, preserve drafts after failures, and keep every primary action reachable at narrow widths. Announce status changes and keep errors attached to the action that caused them.

## Generation order

1. Build the shared shell and navigation, then frame Chat and Settings once so other screens can reuse those patterns.
2. Connect Chat capture, the saved receipt, Brain, and saved-item detail.
3. Connect Agents, editor, assignment thread, source picker, citation detail, and activity.
4. Add the planned decision, repeat, and routine frames. Use frame names to distinguish planned capabilities from currently implemented behavior.
5. Complete all Gateway and Settings tabs, inspector links, state variants, and narrow layouts. Verify every listed tab has a distinct clickable view and every primary action has a destination or a visible status change.

Use fictional Atlas project content and synthetic screenshots and links throughout. Simulate saves, summaries, runs, and schedule changes inside the prototype.

## OpenManusWeb references for the next pass

The [OpenManusWeb interface](https://github.com/YunQiAI/OpenManusWeb/blob/dev_web_app/app/web/README.md) provides the browser reference for chat, run progress, and files. The [upstream OpenManus quick start](https://github.com/FoundationAgents/OpenManus#quick-start) documents the terminal, MCP, and multi-agent entry points.

Use the [backend comparison](openmanus-backend-check.md) to identify which interactions can use existing Poseidon data and which need simulated states in the prototype.

- **Run progress beside the conversation.** The fork documents a split view for chat and execution logs. In Poseidon, keep Chat or the assignment thread in place and use the existing inspector. Show a short current step in the thread with a **View activity** action. The inspector shows milestones and expandable execution details. In narrow layouts, it opens as a dismissible panel. [OpenManusWeb development log](https://github.com/YunQiAI/OpenManusWeb/blob/dev_web_app/DEVELOPMENT_LOG.md)
- **Outputs you can reopen.** Adapt the fork's workspace file view into typed output rows in Poseidon. A capture receipt offers **Open in Brain** and **Open original**. An assignment result offers **Open review** and passage links. In the prototype, close the thread, reopen the saved output from Brain or Agents, then return to the originating thread. [OpenManusWeb interface](https://github.com/YunQiAI/OpenManusWeb/blob/dev_web_app/app/web/README.md)
- **Clear interruption.** The fork exposes a stop action for live requests. Show **Stop** for a live Chat response, and use **Cancel**, **Retry**, or **Resume** in Assignment Activity only when the displayed state supports the action. Illustrate the difference between a request to stop and a confirmed terminal state when those arrive separately. [OpenManusWeb interface](https://github.com/YunQiAI/OpenManusWeb/blob/dev_web_app/app/web/README.md)
