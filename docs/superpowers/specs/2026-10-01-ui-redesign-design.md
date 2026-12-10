# Poseidon UI Redesign — Grok-Inspired Conversational Interface with Dual-Mode Sidebar

## Purpose

Replace Poseidon's industrial "Nothing OS" frontend with a smooth, clean, professional conversational interface inspired by Grok's dark chat UI. Add a Chat/Agent mode toggle to the sidebar, enabling multi-agent selection alongside session management.

## Success Criteria

- The UI feels smooth, clean, and premium at first glance — no industrial mechanical labels, no dot-matrix grids, no placeholder text
- A toggle at the top of the sidebar switches between Chat mode (sessions) and Agent mode (agent list)
- All existing functionality (sessions, search, rename, delete, trajectory view, inspector panel, approval cards, slash commands, settings, gateway) works identically
- Dark mode is the primary theme; light mode exists with the same warm design language
- No new npm dependencies

## Constraints

- Backend API contract unchanged — all `api/` modules, context providers, and data shapes stay as-is
- The existing `AgentContext` (with full CRUD, health checks, `setActiveAgentId`) is the data source for Agent mode
- Agent mode is frontend-only for now — selecting an agent highlights it and shows its profile; full agent-to-agent chat routing is a future feature
- React 19 + Vite + vanilla CSS custom properties + Lucide React + react-markdown + react-router-dom (all existing)

---

## Design System

### Color Palette (Dark Mode — Primary)

| Token | Value | Usage |
|---|---|---|
| `--bg-canvas` | `#1a1a1a` | Page background — warm charcoal, no grid |
| `--bg-sidebar` | `#141414` | Sidebar background |
| `--bg-surface` | `#242424` | Cards, elevated containers |
| `--bg-elevated` | `#2a2a2a` | Nested cards, input backgrounds |
| `--bg-input` | `#2e2e2e` | Input fields |
| `--bg-hover` | `#333333` | Hover states |
| `--border-subtle` | `rgba(255,255,255,0.06)` | Subtle separators |
| `--border-default` | `rgba(255,255,255,0.08)` | Standard borders |
| `--border-strong` | `rgba(255,255,255,0.12)` | Emphasized borders |
| `--text-primary` | `#e8e8e8` | Body text |
| `--text-secondary` | `#9a9a9a` | Muted text |
| `--text-tertiary` | `#666666` | Disabled text |
| `--text-display` | `#ffffff` | Headings, emphasis |
| `--accent` | `#c9a227` | Warm amber accent |

### Agent Avatar Palette

Deterministic colors assigned by index: `#2dd4bf` (teal), `#f97316` (orange), `#a855f7` (purple), `#3b82f6` (blue), `#ef4444` (red), `#ec4899` (pink).

### Typography

- **UI text:** Inter (400, 500, 600, 700)
- **Code:** JetBrains Mono (400, 500)
- No Space Grotesk, no Doto, no Space Mono

### Shadows

Soft `rgba` shadows replacing the "no shadows" rule:
- `--shadow-sm`: `0 1px 2px rgba(0,0,0,0.3)`
- `--shadow-md`: `0 4px 12px rgba(0,0,0,0.25)`
- `--shadow-lg`: `0 8px 24px rgba(0,0,0,0.3)`

### Border Radii

Larger, softer: `--radius-sm: 8px`, `--radius-md: 12px`, `--radius-lg: 16px`, `--radius-xl: 20px`, `--radius-2xl: 24px`, `--radius-full: 999px`.

### Transitions

Smooth ease-out: `--ease-fast: 150ms ease-out`, `--ease-standard: 250ms ease-out`, `--ease-fluid: 350ms cubic-bezier(0.16, 1, 0.3, 1)`.

### Light Mode

Warm off-white surfaces: `#fafaf9` canvas, `#ffffff` surface, `#f5f5f4` elevated, `#e8e7e5` borders. Same shadows, radii, and transitions.

---

## Layout

Three-column grid:
```
[ ~260px Sidebar ] [ Fluid Center Canvas ] [ Optional Right Panel ]
```

- Sidebar collapses to ~64px (icon-only) via toggle button
- Center canvas has `max-width: 720px` centered message column
- Right panel slides in/out for trajectory/inspector

---

## Sidebar — Dual Mode

### Structure (top to bottom)

1. **Logo + brand** — Poseidon circular logo (32px) + "poseidon" text label
2. **Mode toggle** — Segmented pill: `[ Chat | Agents ]` with sliding active indicator
3. **Mode-specific content:**
   - Chat mode: "New Session" button → session list (with search, rename, delete)
   - Agent mode: Agent avatar list (from `AgentContext.agents`) with name, role, status dot
4. **Footer** — Gateway link, Settings link, Theme toggle

### Chat Mode Content

- "New Session" pill button with `+` icon
- Scrollable session list with:
  - Active session highlight (warm subtle background)
  - Title (truncated), relative timestamp on the right
  - Hover reveals rename/delete action icons
  - Search bar (toggleable)

### Agent Mode Content

- Vertical list of agents from `useAgents().agents`
- Each agent row: colorful avatar circle (deterministic color from `agent.color` or index-based) + display name + role subtitle + status dot (green/gray from `healthStatus`)
- Clicking an agent calls `setActiveAgentId(agent.id)` and navigates to agent profile view
- Active agent has a highlight ring/background
- If no agents: professional empty state with icon and "No agents configured" text
- Small "+" button for future agent creation (disabled with tooltip "Coming soon")

### Mode Toggle Behavior

- State stored in a new `sidebarMode` state (`'chat' | 'agents'`) in `App.jsx` or a context
- Switching modes keeps all state (active session, active agent) intact
- Default mode: `'chat'`

---

## Chat Canvas (Center — Chat Mode)

### Empty State

- Large greeting: "Good evening" (time-based, existing `getGreeting()`)
- Subtitle: "How can I help you today?"
- Quick action cards (rounded, subtle border, hover lift):
  - "Inspect Memory" → `/memory`
  - "System Health" → `/status`
  - "View Skills" → `/skills`
  - "Fresh Session" → `/clear`
- Centered input bar below

### Active Chat

- Scrollable message stream, centered at `max-width: 720px`
- Messages fade in with `slideUp` animation
- Auto-scroll on new messages
- Docked input bar at bottom

### Message Layout

**AI messages:**
- Left-aligned, no bubble background
- 36px colorful avatar circle on the left (agent color)
- Agent name + model tag in muted text below avatar
- Markdown content renders full-width
- Hover reveals action bar below: copy, thumbs up, thumbs down, retry — subtle icon buttons

**User messages:**
- Right-aligned rounded card
- `background: var(--bg-elevated)`, `border-radius: var(--radius-xl)`
- Timestamp below, right-aligned, muted

**Thinking sections:** Collapsible with "Thinking..." label and chevron, smooth height animation.

**Approval cards, execution receipts, memory accordions:** Render inline, inherit new palette from tokens.

### Input Bar

Floating centered pill at the bottom:
```
[ + ] [ textarea: "Message Poseidon..." ] [ ↑ send ]
```

- `max-width: 720px`, `background: var(--bg-surface)`, `border-radius: var(--radius-2xl)`
- `+` button on left (placeholder for future actions)
- Auto-resizing textarea
- Circular send button on right (visible when text present)
- Slash command overlay still works (`/memory`, `/clear`, etc.)
- No telemetry strip, no workspace mode selector, no model name display

---

## Agent View (Center — Agent Mode)

When in Agent mode and an agent is selected, the center canvas shows:

- **Agent profile card** (centered, max-width 600px):
  - Large avatar circle (64px) with agent color
  - Display name (h2), role subtitle, description
  - Status badge (online/offline)
  - Model info from `llmSettings`
- **Details section** with cards for:
  - Personality (the agent's personality text)
  - Tools (list of tool names)
  - Routing signals (list of signal strings)
- **"Start conversation" button** — switches to chat mode with this agent active

When no agent is selected: centered prompt "Select an agent from the sidebar"

---

## Removed Elements (No Placeholders)

These are **deleted entirely**, not replaced with placeholders:
- `POSEIDON // SESSION-XXXXXXXX` status ribbon
- `POSEIDON // 01` hero title
- `POSEIDON // COGNITIVE COCKPIT` badge
- `[ SYSTEM: READY ] · [ 4-TIER COGNITION ] · [ SANDBOX: ACTIVE ]` metadata strip
- `CHAT` / `TRAJECTORY` pill toggle in the status ribbon (trajectory access moves to a subtle button or the right panel)
- `READY` status dot and text
- `LOG` / `INSPECTOR` pill buttons in the ribbon
- Telemetry strip on the input bar (model name, workspace mode)
- All `nothing-label`, `font-dot` CSS utility classes
- Dot-matrix background grid
- All ALL-CAPS mechanical labels

---

## Files

### Modified (CSS full rewrite + JSX restructure)
- `styles/tokens.css` — new palette
- `styles/base.css` — remove grid, update globals
- `styles/animations.css` — smooth keyframes
- `index.html` — font swap
- `App.jsx`, `App.css` — layout + mode state
- `LeftSidebar.jsx`, `LeftSidebar.css` — dual-mode sidebar
- `ChatDock.jsx`, `ChatDock.css` — clean canvas
- `MessageBubble.jsx`, `MessageBubble.css` — Grok message layout
- `MessageInput.jsx`, `MessageInput.css` — floating pill
- `TypingIndicator.jsx`, `TypingIndicator.css` — smooth dots
- `RightPanel.jsx`, `RightPanel.css` — softened inspector

### New
- `components/AgentView/AgentView.jsx` — agent profile center view
- `components/AgentView/AgentView.css` — agent view styles

### Unchanged
- All `api/` modules, all `context/` providers, all `hooks/`
- `ApprovalCard/`, `ArchitectureMap/`, `TrajectoryView/`, `ExecutionReceipt.jsx`, `MemoryAccordion.jsx`
- `pages/Gateway/`, `pages/Settings/`, `pages/Overview/`
- `vite.config.js`, `main.jsx`
