# Poseidon Grok-Inspired Ocean UI Refactor Plan

**Date:** 2026-10-03  
**Status:** Proposed  
**Scope:** `frontend/` only  
**Primary objective:** Make Chat, Gateway, Settings, Trajectory, and Inspector feel like one coherent Grok-inspired product while replacing the current decorative yellow accent with a Poseidon ocean-blue identity.

## 1. Outcome

The completed interface should retain Poseidon's existing information architecture and functionality, but present it through a calmer, more consistent visual system:

- near-black application canvas;
- softly separated neutral surfaces;
- high-contrast white primary text and restrained gray metadata;
- ocean blue for selection, focus, progress, links, and primary actions;
- generous spacing and rounded controls consistent with the current Chat surface;
- monospace typography only for technical content such as IDs, models, timestamps, schemas, and payloads;
- green, orange, and red reserved for actual success, caution, and danger states—not product decoration.

This is a visual-system refactor, not a redesign of backend behavior or page capabilities.

## 2. Non-Negotiable Rules

1. Do not copy Grok trademarks, logos, proprietary illustrations, or exact assets. Use its visual qualities as direction only.
2. Do not change API contracts, routes, persistence, state ownership, or backend behavior.
3. Do not delete existing functionality to simplify the UI.
4. Preserve current uncommitted user work. Inspect `git diff` before editing each affected file.
5. Implement the theme through shared tokens and reusable primitives. Do not perform an isolated page-by-page color replacement.
6. Remove yellow as a navigation, selection, progress, graph, and brand accent.
7. Preserve semantic colors:
   - blue: interactive/brand/selected/in-progress;
   - green: connected, healthy, successful;
   - orange: genuine caution or guarded operation;
   - red: destructive, denied, disconnected, or failed.
8. Every interactive element must have visible hover, active, disabled, and keyboard-focus states.
9. Dark and light modes must both remain usable, even though dark mode is the primary design target.
10. All existing frontend tests, lint checks, and production builds must continue to pass.

## 3. Visual Foundation

### 3.1 Proposed color contract

Implement these as semantic CSS custom properties in `frontend/src/styles/tokens.css`. Component styles must consume the semantic names rather than repeat raw hex values.

| Token | Dark value | Light value | Intended use |
|---|---:|---:|---|
| `--color-canvas` | `#0A0C0F` | `#F6F8FA` | Root application background |
| `--color-sidebar` | `#0D0F12` | `#FFFFFF` | Primary navigation surface |
| `--color-surface-1` | `#111419` | `#FFFFFF` | Cards and main panels |
| `--color-surface-2` | `#171B21` | `#F0F3F6` | Raised controls and selected rows |
| `--color-surface-3` | `#20252C` | `#E7EBF0` | Hovered or emphasized surfaces |
| `--color-border-subtle` | `rgba(255,255,255,.08)` | `rgba(15,23,42,.10)` | Default separators |
| `--color-border-strong` | `rgba(255,255,255,.15)` | `rgba(15,23,42,.18)` | Focused group boundaries |
| `--color-text-primary` | `#F3F5F7` | `#111827` | Headings and primary content |
| `--color-text-secondary` | `#A5ACB7` | `#4B5563` | Labels and supporting copy |
| `--color-text-tertiary` | `#6F7885` | `#7B8491` | Timestamps and quiet metadata |
| `--color-accent` | `#2F81F7` | `#0969DA` | Poseidon primary blue |
| `--color-accent-hover` | `#58A6FF` | `#0550AE` | Hovered primary action |
| `--color-accent-strong` | `#1F6FEB` | `#0349B4` | Pressed/selected state |
| `--color-accent-soft` | `rgba(47,129,247,.14)` | `rgba(9,105,218,.10)` | Selected rows and chips |
| `--color-accent-border` | `rgba(88,166,255,.38)` | `rgba(9,105,218,.28)` | Selected control border |
| `--color-ocean-cyan` | `#38BDF8` | `#0284C7` | Secondary data-series accent |
| `--color-success` | `#3DDC84` | `#15803D` | Healthy/connected/success |
| `--color-warning` | `#F59E0B` | `#B45309` | Genuine caution only |
| `--color-danger` | `#F85149` | `#CF222E` | Error/destructive/denied |
| `--focus-ring` | `0 0 0 3px rgba(47,129,247,.28)` | same | Keyboard focus |

If the existing token names are already widely consumed, preserve them as compatibility aliases while migrating components to the semantic contract.

### 3.2 Shape and elevation

- Main cards: `16px` radius.
- Inputs, toolbar controls, and buttons: `10px` to `12px` radius.
- Pills, segmented controls, and status chips: fully rounded where appropriate.
- Use borders and small tonal changes instead of heavy shadows.
- Reserve stronger elevation for floating menus, dialogs, and overlays.
- Remove sharp brutalist outlines except where a technical visualization benefits from them.

### 3.3 Typography

- Continue using Inter for navigation, headings, buttons, labels, descriptions, and message content.
- Continue using JetBrains Mono for model identifiers, run IDs, timestamps, JSON, schema values, tool names, metrics, and event payloads.
- Remove all-uppercase/monospace styling from ordinary navigation and explanatory text.
- Use sentence case for page titles, tabs, buttons, and empty states.
- Use compact uppercase labels only for small telemetry categories where scanning benefits from them.

### 3.4 Interaction language

- Selected navigation: subtle blue-tinted surface plus blue icon/text or a narrow blue indicator.
- Primary button: solid blue with white text.
- Secondary button: neutral surface with a subtle border; blue on hover/focus.
- Active tab: blue text and a 2px blue underline or soft-blue pill—not a yellow underline.
- Links: ocean blue with a lighter hover state.
- Progress: blue-to-cyan tonal range.
- Focus: consistent blue focus ring, never yellow.

## 4. Surface-by-Surface Design Specification

### 4.1 Application shell and left sidebar

**Files:**

- `frontend/src/App.css`
- `frontend/src/components/LeftSidebar/LeftSidebar.jsx`
- `frontend/src/components/LeftSidebar/LeftSidebar.css`
- relevant shared button/icon styles under `frontend/src/components/common/`

**Changes:**

- Make the sidebar and content canvas subtly distinct without a high-contrast vertical wall.
- Preserve Chat/Agents segmented navigation, but use a soft-blue selected state.
- Make New Chat a neutral raised control with blue hover/focus feedback.
- Standardize conversation rows: consistent height, radius, icon size, truncation, timestamp alignment, and selected treatment.
- Replace arbitrary orange/yellow avatar accents with a deterministic ocean palette: deep blue, royal blue, sky blue, cyan, and teal.
- Keep Gateway and Settings visually consistent with conversation navigation.
- Make the Light/Dark control read as a setting rather than a loose text row.
- Ensure the collapsed sidebar retains tooltips and keyboard accessibility.

**Acceptance:**

- Active items are identifiable without relying on text color alone.
- Long conversation names truncate without moving timestamps.
- Expanded and collapsed states work at every supported viewport.
- No yellow remains in sidebar branding or selection.

### 4.2 Chat workspace and message composer

**Files:**

- `frontend/src/components/ChatDock/ChatDock.jsx`
- `frontend/src/components/ChatDock/ChatDock.css`
- message, composer, approval, and empty-state components used by ChatDock

**Changes:**

- Keep the current clean Grok-like conversation layout as the visual baseline for the rest of the app.
- Use blue for send, stop, regenerate-hover, links, selected mode, streaming state, and composer focus.
- Keep assistant messages on neutral dark surfaces and user messages clearly distinct without excessive contrast.
- Restyle the model and run-ID metadata as quiet technical text/chips; run IDs should use a subtle blue tint on hover or selection.
- Unify copy/like/dislike/regenerate icon sizes, hit areas, and hover states.
- Style approval prompts as structured cards: blue for informational context, orange for guarded action, red only for destructive risk.
- Preserve loading, stopped-generation, error, tool-call, and approval states.

**Acceptance:**

- Composer is usable with mouse and keyboard and displays a visible focus state.
- Streaming/stopped/error messages remain visually distinct.
- Model name and run ID never overpower the assistant name or answer.
- Narrow layouts do not clip message actions or the composer.

### 4.3 Inspector: Turn, Topology, and Telemetry

**Files:**

- `frontend/src/components/RightPanel/RightPanel.jsx`
- `frontend/src/components/RightPanel/RightPanel.css`
- `frontend/src/components/ArchitectureMap/ArchitectureMap.jsx`
- `frontend/src/components/ArchitectureMap/ArchitectureMap.css`

**Changes:**

- Replace every yellow active-tab line, label, timeline marker, memory heading, and diagram path with the appropriate blue/cyan token.
- Use neutral cards for run metadata and recalled memories.
- Give Semantic, Episodic, and Procedural memory related-but-distinct ocean tones rather than unrelated status colors.
- Simplify dense borders and remove decorative visual noise.
- Keep the topology diagram readable:
  - active runtime path: primary blue;
  - return path or secondary data flow: cyan;
  - inactive nodes and edges: neutral gray;
  - caution/denied state: semantic warning/danger only when data reports it.
- Make telemetry rows consistent with Settings metric cards.
- Ensure the resizable panel retains usable minimum and maximum widths.

**Acceptance:**

- Tabs remain obvious at a glance and are keyboard navigable.
- IDs and timestamps can be selected/copied.
- Architecture labels remain legible at the smallest supported inspector width.
- Diagram meaning does not rely only on color; labels or line styles differentiate paths.

### 4.4 Trajectory view

**Files:**

- `frontend/src/components/TrajectoryView/TrajectoryView.jsx`
- `frontend/src/components/TrajectoryView/TrajectoryView.css`
- any event-detail subcomponents imported by the view

**Changes:**

- Replace the current yellow selected-event rail, active tab, and waterfall highlights with blue.
- Use shades of blue/cyan for Input, Model, and Tool duration segments while keeping row labels and legends explicit.
- Reduce or remove the dense dotted-grid treatment behind event details. If retained, reduce opacity so it does not compete with content.
- Use neutral event rows, soft hover feedback, and a blue selected state.
- Reserve mono for payloads, timing, schemas, run data, and event labels—not prose descriptions.
- Add consistent empty, loading, and error states.
- Keep the timeline and event details usable without a mouse.

**Acceptance:**

- The selected event is recognizable through background, indicator, and focus state.
- Waterfall segments remain distinguishable for color-vision deficiencies.
- Search, detail tabs, copy, close, and export controls use the shared interaction states.
- Large trajectories scroll smoothly without horizontal layout breakage.

### 4.5 Gateway and API Ledger

**Files:**

- `frontend/src/pages/Gateway/Gateway.jsx`
- `frontend/src/pages/Gateway/Gateway.css`
- shared empty-state, select, tab, badge, and table components

**Changes:**

- Restyle the page header, chat-scope selector, channel tabs, counts, and Open in Chat action using the shared shell.
- Use blue for the selected channel, connected state emphasis, links, and primary actions.
- Display planned channels with neutral Planned badges rather than yellow badges.
- Treat disconnected/failed states semantically; do not show red unless a configured channel has actually failed.
- Replace the oversized bordered empty region with a focused empty-state card that explains whether a channel is unconfigured, planned, disconnected, or has no events.
- Align event ledger rows with the visual density and selection behavior of Trajectory events.
- Ensure filters and the selected conversation are visible without dominating the page.

**Acceptance:**

- All Channels, Web/CLI, Telegram, and planned-channel states are visually distinct.
- Planned does not look like a warning.
- Connected, disconnected, empty, loading, and error states are implemented and testable.
- Opening an event in chat preserves existing routing behavior.

### 4.6 Settings: Models, Memory, and Security

**Files:**

- `frontend/src/pages/Settings/Settings.jsx`
- `frontend/src/pages/Settings/Settings.css`
- common table, card, tab, input, badge, and button components used by Settings

**Changes:**

- Use the same blue tab language across Models & Endpoints, Memory Studio, and Harness & Security.
- Convert the current large card outlines into calmer layered surfaces with stronger internal spacing.
- Models & Endpoints:
  - blue primary connectivity action;
  - neutral read-only field surfaces;
  - green only for verified connectivity;
  - visually separate instructions from live configuration values.
- Memory Studio:
  - blue/cyan progress visualization for unconsolidated turns;
  - consistent metric cards;
  - cleaner facts table with sticky headers if the list is long;
  - blue primary Consolidate action with loading/disabled/success/error states;
  - deduplicate repeated visual treatments between facts and procedural skills.
- Harness & Security:
  - read/auto-run badges: neutral or blue;
  - guarded actions: orange only because they represent caution;
  - approval-required/destructive actions: orange or red according to actual risk;
  - remove yellow as the default outline for permission badges;
  - make SandboxGuard and DLP cards informational, with green used only when an actual runtime health check confirms operation.
- Preserve exact security meaning; this phase must not cosmetically represent an unverified protection as active.

**Acceptance:**

- Each tab has loading, empty, success, and error presentation where its data can fail.
- Tables remain readable at laptop widths and can scroll safely when necessary.
- Security badges communicate policy tier through text and icon as well as color.
- No decorative yellow remains in progress, tabs, cards, buttons, or tables.

## 5. Implementation Phases

### Phase 0 — Baseline and visual inventory

1. Run `git status --short` and inspect current frontend diffs.
2. Capture baseline screenshots for:
   - populated Chat;
   - stopped-generation Chat;
   - all three Inspector tabs;
   - Trajectory list and event details;
   - Gateway connected, planned, and empty states;
   - all three Settings tabs;
   - dark and light modes.
3. Inventory raw colors and yellow-related tokens with `rg` across `frontend/src`.
4. Record the routes, local state, or fixtures needed to reproduce each screenshot.

**Exit criterion:** Every reference surface has a reproducible baseline and every decorative yellow usage is mapped to a semantic replacement.

### Phase 1 — Tokens and global primitives

1. Implement the semantic color contract in `styles/tokens.css`.
2. Normalize root typography, body background, selection color, scrollbar, and focus-visible behavior in `styles/base.css`.
3. Update animations to respect `prefers-reduced-motion`.
4. Update shared buttons, tabs, badges, inputs, cards, tooltips, empty states, and tables before page-specific CSS.
5. Add compatibility aliases for legacy tokens, then migrate consumers incrementally.

**Exit criterion:** A shared primitive gallery or existing representative page demonstrates all control states in dark and light mode.

### Phase 2 — Application shell and Chat

1. Refactor the sidebar and app layout.
2. Normalize Chat/Trajectory segmented navigation.
3. Refine assistant/user messages, metadata, actions, approvals, and composer states.
4. Verify collapsed sidebar and inspector-open layouts.

**Exit criterion:** Chat becomes the signed-off reference surface for the remaining pages.

### Phase 3 — Inspector and technical visualizations

1. Refactor Turn and Telemetry cards.
2. Re-theme Topology SVG/CSS using blue/cyan paths and neutral nodes.
3. Refactor Trajectory event list, waterfall, detail tabs, and payload surfaces.
4. Reduce decorative grid/noise and confirm technical readability.

**Exit criterion:** Chat, Inspector, Topology, and Trajectory appear to belong to the same application at every supported panel width.

### Phase 4 — Gateway and Settings

1. Apply the shared page header, card, tab, filter, table, badge, and empty-state components.
2. Correct Gateway planned/connected/disconnected visual semantics.
3. Refactor Models & Endpoints, Memory Studio, and Harness & Security.
4. Verify real status data drives semantic colors.

**Exit criterion:** Gateway and Settings use no local decorative accent colors and contain no misleading health/status treatments.

### Phase 5 — Responsive, accessibility, and light mode

1. Test at `1280x720`, `1440x900`, and `1920x1080`.
2. Test inspector widths from the current supported minimum through maximum.
3. Test keyboard traversal, visible focus, screen-reader labels, table overflow, and reduced motion.
4. Check WCAG AA contrast for body text, buttons, tabs, badges, and focused controls.
5. Finish light-mode token overrides instead of patching individual components.

**Exit criterion:** Critical flows are usable without a mouse and no supported viewport has unintended horizontal overflow.

### Phase 6 — Regression and visual release gate

1. Run frontend lint and production build.
2. Run existing tests and add focused tests for semantic UI states where practical.
3. Capture the same screenshot matrix used in Phase 0.
4. Compare before/after screenshots for spacing, truncation, state accuracy, and consistency.
5. Search again for disallowed hard-coded yellow colors and legacy accent tokens.

**Exit criterion:** Automated checks pass and the visual QA matrix is approved.

## 6. Required State Matrix

| Surface | States that must be checked |
|---|---|
| Sidebar | default, hover, selected, collapsed, long title, empty history |
| Chat | empty, populated, streaming, stopped, tool call, approval, error |
| Composer | empty, focused, typing, sending, disabled, stop action |
| Inspector | closed, Turn, Topology, Telemetry, narrow, wide, no data |
| Trajectory | loading, empty, populated, selected event, search, event error |
| Gateway | all channels, connected, planned, disconnected, empty, error |
| Model settings | configured, missing key, testing, connected, failed |
| Memory Studio | loading, populated, no facts, consolidation running/success/failure |
| Security | read, guarded, approval-required, denied/unknown tool |
| Theme | dark, light, reduced motion, keyboard focus |

## 7. Automated and Manual Verification

Run from `Poseidon/frontend`:

```powershell
npm run lint
npm run build
```

Also run the repository's frontend test command if one exists in `package.json`.

Recommended static checks:

```powershell
rg -n --glob "*.css" --glob "*.jsx" "#(?:facc15|eab308|fbbf24|d4a900)|yellow|amber" src
rg -n --glob "*.css" "#[0-9a-fA-F]{3,8}|rgb\(|hsl\(" src
```

The first command is a review gate, not an automatic failure for every occurrence: legitimate warning semantics may remain, but each match must be inspected. Raw colors in the second result should normally exist only in the token files or in data visualization definitions that cannot consume CSS variables.

Manual checks:

- Tab through every primary page and confirm the focus order is logical.
- Verify selected, hover, and focus states are distinguishable.
- Confirm blue accents do not imply success; green remains reserved for verified success.
- Confirm planned integrations do not look failed or risky.
- Verify topology and timeline meaning with color disabled or desaturated.
- Confirm message, event, and table content remains selectable and copyable.

## 8. Suggested Delivery Sequence

Keep changes reviewable and reversible:

1. **PR/commit 1 — Theme foundation:** token contract, base styles, shared primitives.
2. **PR/commit 2 — Shell and Chat:** sidebar, chat header, messages, composer, common navigation.
3. **PR/commit 3 — Inspector and Trajectory:** Turn, Topology, Telemetry, event timeline.
4. **PR/commit 4 — Gateway:** channel navigation, ledger, channel-state empty screens.
5. **PR/commit 5 — Settings:** model, memory, and security surfaces.
6. **PR/commit 6 — Accessibility and visual QA:** responsive fixes, light mode, tests, final screenshots.

Do not combine behavior changes with these visual commits unless a small accessibility correction requires it. Record any discovered behavioral defects separately.

## 9. Definition of Done

The refactor is complete only when:

- every supplied screen uses the same shared surface, typography, spacing, and interaction language;
- Poseidon blue is the sole product accent for navigation, selection, progress, focus, and primary actions;
- yellow is absent as a decorative or general-purpose accent;
- warning and danger colors appear only when the underlying state justifies them;
- dark and light modes use the same semantic token system;
- no existing frontend capability or route is lost;
- keyboard focus, contrast, reduced motion, and responsive checks pass;
- lint, tests, and production build pass;
- before/after screenshots have been reviewed at the target viewport sizes.

## 10. Out of Scope

- Backend API or database changes.
- New agent, memory, gateway, or security capabilities.
- Changes to how model, approval, tool, or telemetry state is computed.
- Copying Grok logos, assets, or exact proprietary layouts.
- Large animation systems, 3D effects, or decorative ocean imagery.
- Replacing the current frontend framework or component architecture.

