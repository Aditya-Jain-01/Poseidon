# Poseidon UI Redesign — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace Poseidon's industrial Nothing OS frontend with a smooth, clean, professional Grok-inspired conversational UI, adding a Chat/Agent dual-mode sidebar toggle.

**Architecture:** Full CSS rewrite (tokens, base, animations, all component styles) + targeted JSX restructuring (sidebar, chat canvas, messages, input, new AgentView). API layer, contexts, and routing unchanged.

**Tech Stack:** React 19, Vite, vanilla CSS custom properties, Lucide React, react-markdown, react-router-dom (all existing — zero new dependencies).

**Spec:** [`docs/superpowers/specs/2026-10-01-ui-redesign-design.md`](file:///d:/agentic_harness/Poseidon/docs/superpowers/specs/2026-10-01-ui-redesign-design.md)

## Global Constraints

- No new npm dependencies
- Backend API contract unchanged
- All existing features must survive (sessions, search, rename, delete, trajectory, inspector, approval cards, slash commands, settings, gateway)
- Dark mode primary; light mode warm variant
- Commit convention: `feat(ui): ...` / `refactor(ui): ...`

## Review Focus

1. **Session CRUD after sidebar refactor** — `switchSession`, `createNewSession`, `deleteSession` must fire correctly from the redesigned sidebar in Chat mode
2. **Slash command overlay** — the floating input bar must still show the command picker when `/` is typed
3. **Agent mode data binding** — `useAgents()` data correctly renders in the agent list; `setActiveAgentId` fires on click
4. **Mode toggle state persistence** — switching Chat / Agent mode preserves active session and active agent independently
5. **Approval cards inline** — `ApprovalCard` renders inside the message stream with the new palette

---

## Task 1: Design System Foundation — Tokens + Base + Animations

**Files:**
- Modify: `frontend/src/styles/tokens.css` (full rewrite)
- Modify: `frontend/src/styles/base.css` (full rewrite)
- Modify: `frontend/src/styles/animations.css` (full rewrite)

**Interfaces:**
- Consumes: Nothing (foundation)
- Produces: All CSS custom properties consumed by every component: `--bg-canvas`, `--bg-surface`, `--bg-sidebar`, `--bg-elevated`, `--bg-input`, `--bg-hover`, `--text-primary`, `--text-secondary`, `--text-tertiary`, `--text-display`, `--border-subtle`, `--border-default`, `--border-strong`, `--accent`, `--avatar-teal`, `--avatar-orange`, `--avatar-purple`, `--avatar-blue`, `--avatar-red`, `--avatar-pink`, `--shadow-sm`, `--shadow-md`, `--shadow-lg`, `--radius-sm` through `--radius-full`, `--font-sans`, `--font-heading`, `--font-mono`, `--ease-fast`, `--ease-standard`, `--ease-fluid`, `--sidebar-width`, `--sidebar-collapsed-width`. Animation classes: `.animate-fade-in`, `.animate-slide-up`.

- [ ] **Step 1: Rewrite `tokens.css`**

Replace the entire file. Dark mode (`:root, [data-theme="dark"]`):
- Canvas `#1a1a1a`, sidebar `#141414`, surface `#242424`, elevated `#2a2a2a`, input `#2e2e2e`, hover `#333333`
- Borders as `rgba(255,255,255, 0.06/0.08/0.12)`
- Text `#e8e8e8` / `#9a9a9a` / `#666666` / `#ffffff`
- Accent `#c9a227`, agent avatar colors as `--avatar-*` tokens
- Shadows: `sm`, `md`, `lg` with `rgba(0,0,0,...)` values
- Radii: sm=8, md=12, lg=16, xl=20, 2xl=24, full=999
- Fonts: Inter sans, JetBrains Mono mono
- Easing: fast=150ms, standard=250ms, fluid=350ms
- Layout: `--sidebar-width: 260px`, `--sidebar-collapsed-width: 64px`
- Keep all legacy aliases (`--bg`, `--panel`, `--ink`, `--muted`, etc.) pointing to new tokens for compatibility with untouched components

Light mode (`[data-theme="light"]`): warm off-white — canvas `#fafaf9`, surface `#ffffff`, elevated `#f5f5f4`, sidebar `#f0efed`, text-primary `#1a1a1a`, text-secondary `#666666`.

- [ ] **Step 2: Rewrite `base.css`**

- Remove `background-image: radial-gradient(...)` from `body` — set plain `background: var(--bg-canvas)`
- Remove `[data-theme="light"] body` radial gradient rule
- Update scrollbar thumb to `var(--border-strong)` with `border-radius: var(--radius-full)`
- Remove `.nothing-label` and `.font-dot` utility classes
- Update `code` background to `var(--bg-elevated)`, border to `var(--border-default)`
- Update `pre` background to `var(--bg-surface)`
- Remove `letter-spacing: -0.02em` from headings
- Replace `button:active { transform: scale(0.97) }` with `button:active { opacity: 0.8 }`
- Keep `.truncate`, `.muted`, `.mono` utilities

- [ ] **Step 3: Rewrite `animations.css`**

```css
@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}
@keyframes slideUp {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}
@keyframes slideInRight {
  from { opacity: 0; transform: translateX(12px); }
  to { opacity: 1; transform: translateX(0); }
}
@keyframes pulseDot {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 1; }
}
.animate-fade-in { animation: fadeIn 300ms ease-out both; }
.animate-slide-up { animation: slideUp 350ms ease-out both; }
.animate-slide-right { animation: slideInRight 300ms ease-out both; }
```

- [ ] **Step 4: Commit**

```bash
git add frontend/src/styles/
git commit -m "feat(ui): Grok-warm design system — tokens, base, animations"
```

---

## Task 2: Font Swap — index.html

**Files:**
- Modify: `frontend/index.html`

**Interfaces:**
- Consumes: Nothing
- Produces: Inter and JetBrains Mono font availability for all components

- [ ] **Step 1: Replace the Google Fonts `<link>` tag**

Find the existing font import (Space Grotesk, Doto, Space Mono) and replace with:
```html
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
```

- [ ] **Step 2: Commit**

```bash
git add frontend/index.html
git commit -m "feat(ui): swap fonts to Inter + JetBrains Mono"
```

---

## Task 3: Layout Shell — App.jsx + App.css

**Files:**
- Modify: `frontend/src/App.jsx`
- Modify: `frontend/src/App.css`

**Interfaces:**
- Consumes: Design tokens from Task 1; `ChatProvider`, `HealthProvider`, `AgentProvider`, `ThemeProvider` (unchanged)
- Produces: `sidebarMode` state (`'chat' | 'agents'`) passed to LeftSidebar; layout grid consumed by LeftSidebar, ChatDock/AgentView, RightPanel

- [ ] **Step 1: Add `sidebarMode` state to `AppLayout`**

```jsx
const [sidebarMode, setSidebarMode] = useState('chat');
```

- [ ] **Step 2: Update the Routes to include AgentView**

Add an import for the new `AgentView` component (created in Task 8). Conditionally render `AgentView` or `ChatDock` based on `sidebarMode`:

```jsx
<Routes>
  <Route path="/" element={sidebarMode === 'agents' ? <AgentView /> : <ChatDock />} />
  <Route path="/gateway" element={<Gateway />} />
  <Route path="/settings" element={<Settings />} />
</Routes>
```

- [ ] **Step 3: Pass mode props to LeftSidebar**

```jsx
<LeftSidebar
  sidebarMode={sidebarMode}
  onModeChange={setSidebarMode}
  isCollapsed={isLeftCollapsed}
  onToggleCollapse={handleToggleLeft}
/>
```

- [ ] **Step 4: Rewrite `App.css`**

Layout grid: `grid-template-columns: var(--sidebar-width) 1fr auto;`
When collapsed: `grid-template-columns: var(--sidebar-collapsed-width) 1fr auto;`
Remove any Nothing OS specific styling. Clean transitions on column resize.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/App.jsx frontend/src/App.css
git commit -m "refactor(ui): layout shell with sidebarMode state and grid update"
```

---

## Task 4: Dual-Mode Sidebar — LeftSidebar

**Files:**
- Modify: `frontend/src/components/LeftSidebar/LeftSidebar.jsx` (major restructure)
- Modify: `frontend/src/components/LeftSidebar/LeftSidebar.css` (full rewrite)

**Interfaces:**
- Consumes: `sidebarMode` and `onModeChange` props from Task 3; `useChat()` for sessions; `useAgents()` for agent list + `setActiveAgentId` + `healthStatus`; `useTheme()`; `useNavigate()`; design tokens from Task 1
- Produces: Session navigation via `switchSession(id)` and `createNewSession()` in Chat mode; agent selection via `setActiveAgentId(id)` in Agent mode

- [ ] **Step 1: Accept new props and add agent context**

```jsx
export function LeftSidebar({ sidebarMode, onModeChange, isCollapsed, onToggleCollapse }) {
  const { agents, activeAgentId, setActiveAgentId, healthStatus } = useAgents();
  // ... existing useChat(), useTheme(), etc.
```

- [ ] **Step 2: Add the mode toggle component**

Below the logo/brand header, render a segmented toggle:

```jsx
<div className="mode-toggle-container">
  <div className="mode-toggle-pill">
    <button
      className={`mode-toggle-btn ${sidebarMode === 'chat' ? 'active' : ''}`}
      onClick={() => onModeChange('chat')}
    >Chat</button>
    <button
      className={`mode-toggle-btn ${sidebarMode === 'agents' ? 'active' : ''}`}
      onClick={() => onModeChange('agents')}
    >Agents</button>
    <div className={`mode-toggle-slider ${sidebarMode}`} />
  </div>
</div>
```

The slider is an absolute-positioned pill that slides left/right via CSS `transform: translateX(...)` based on the `sidebarMode` class.

- [ ] **Step 3: Conditionally render Chat mode or Agent mode content**

Extract existing session list JSX into a Chat mode section. Add Agent mode:

```jsx
{sidebarMode === 'agents' && (
  <div className="agent-list">
    {agents.length === 0 ? (
      <div className="agent-empty-state">
        <Users size={24} />
        <p>No agents configured</p>
      </div>
    ) : (
      agents.map((agent, index) => {
        const isActive = agent.id === activeAgentId;
        const status = healthStatus[agent.id]?.status || 'offline';
        const avatarColors = ['#2dd4bf','#f97316','#a855f7','#3b82f6','#ef4444','#ec4899'];
        const color = agent.color || avatarColors[index % avatarColors.length];
        return (
          <div key={agent.id} className={`agent-item ${isActive ? 'active' : ''}`}
            onClick={() => { setActiveAgentId(agent.id); navigate('/'); }}>
            <div className="agent-avatar" style={{ backgroundColor: color }}>
              {agent.avatar || agent.display_name?.[0] || 'A'}
            </div>
            <div className="agent-info">
              <span className="agent-name">{agent.display_name}</span>
              <span className="agent-role">{agent.role || 'Agent'}</span>
            </div>
            <span className={`agent-status-dot ${status}`} />
          </div>
        );
      })
    )}
  </div>
)}
```

- [ ] **Step 4: Rewrite `LeftSidebar.css`**

Complete rewrite with warm palette:
- Sidebar: `background: var(--bg-sidebar)`, `border-right: 1px solid var(--border-subtle)`, smooth width transition
- Mode toggle pill: `background: var(--bg-elevated)`, `border-radius: var(--radius-full)`, inner buttons transparent, active state via sliding indicator with `background: var(--bg-surface)`, `border-radius: var(--radius-full)`, `transition: transform var(--ease-standard)`
- Session items: `padding: 8px 12px`, `border-radius: var(--radius-md)`, hover `background: var(--bg-hover)`, active `background: var(--bg-active)`
- Agent items: avatar circle `40px`, colored background, white text, status dot `8px` circle (green `#22c55e` for online, gray for offline)
- Collapsed state: hide text labels, show only logo + icons + avatar circles

- [ ] **Step 5: Verify Chat mode operations**

Test: create new session, switch sessions, rename, delete, search.

- [ ] **Step 6: Verify Agent mode rendering**

Test: agents list renders from context, clicking agent highlights it, status dots reflect health state.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/components/LeftSidebar/
git commit -m "feat(ui): dual-mode sidebar with Chat/Agents toggle"
```

---

## Task 5: Chat Canvas — ChatDock

**Files:**
- Modify: `frontend/src/components/ChatDock/ChatDock.jsx`
- Modify: `frontend/src/components/ChatDock/ChatDock.css` (full rewrite)

**Interfaces:**
- Consumes: `useChat()`, design tokens from Task 1
- Produces: Chat canvas container hosting message list and input bar

- [ ] **Step 1: Remove the status ribbon entirely**

Delete `chat-canvas-status-ribbon` div. Replace with minimal top area: session title centered in small muted text + `PanelRight`/`PanelRightClose` icon button for inspector toggle + small `Terminal` icon button for trajectory view toggle.

- [ ] **Step 2: Redesign the empty state hero**

Replace industrial hero with warm greeting + subtitle + 4 action cards (Inspect Memory, System Health, View Skills, Fresh Session) + centered input bar.

- [ ] **Step 3: Rewrite `ChatDock.css`**

- Canvas: `display: flex; flex-direction: column; height: 100%;`
- Messages: `max-width: 720px; margin: 0 auto; padding: 24px 16px; flex: 1; overflow-y: auto;`
- Hero: centered flex column, greeting `font-size: 2rem; font-weight: 600; color: var(--text-display)`
- Action cards: `background: var(--bg-surface)`, rounded, hover lift

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/ChatDock/
git commit -m "feat(ui): clean chat canvas with warm greeting hero"
```

---

## Task 6: Message Bubbles — Grok Layout

**Files:**
- Modify: `frontend/src/components/ChatDock/MessageBubble.jsx`
- Modify: `frontend/src/components/ChatDock/MessageBubble.css` (full rewrite)

**Interfaces:**
- Consumes: `message` prop, `useChat()`, `useHealth()`, `useAgents()`, `useTheme()`, design tokens
- Produces: Rendered message elements

- [ ] **Step 1: Restructure AI message layout**

Left-aligned: `36px` colorful avatar circle + agent name/model header + markdown content + hover action bar (copy, thumbs up/down, retry).

- [ ] **Step 2: Restructure user message layout**

Right-aligned: rounded card with `var(--bg-elevated)` background + muted timestamp below.

- [ ] **Step 3: Preserve sub-components**

Thinking accordion, approval cards, execution receipts, memory accordions render inside `ai-message-content` wrapper.

- [ ] **Step 4: Rewrite `MessageBubble.css`**

AI: no background, flex row with avatar + content, hover reveals actions.
User: right-aligned pill, `border-radius: var(--radius-xl)`.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ChatDock/MessageBubble.*
git commit -m "feat(ui): Grok-style messages — avatar blocks + user pills"
```

---

## Task 7: Input Bar — Floating Pill

**Files:**
- Modify: `frontend/src/components/ChatDock/MessageInput.jsx`
- Modify: `frontend/src/components/ChatDock/MessageInput.css` (full rewrite)

**Interfaces:**
- Consumes: `onSend`, `disabled`, `isHero` props; `useHealth()`, `useChat()`; design tokens
- Produces: `onSend(text)` callback; slash command overlay

- [ ] **Step 1: Simplify JSX to floating pill**

Remove telemetry strip and workspace mode selector. New structure: `[ + ] [ textarea ] [ send ]`. Keep slash command detection + overlay.

- [ ] **Step 2: Rewrite `MessageInput.css`**

Pill: `max-width: 720px; background: var(--bg-surface); border-radius: var(--radius-2xl); box-shadow: var(--shadow-md);`
Send button: circular, inactive muted, active white.

- [ ] **Step 3: Verify slash commands work**

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/ChatDock/MessageInput.*
git commit -m "feat(ui): floating pill input bar"
```

---

## Task 8: Agent View — New Component

**Files:**
- Create: `frontend/src/components/AgentView/AgentView.jsx`
- Create: `frontend/src/components/AgentView/AgentView.css`

**Interfaces:**
- Consumes: `useAgents()` (activeAgent, healthStatus, llmSettings); design tokens
- Produces: Agent profile view; empty state when no agent selected

- [ ] **Step 1: Create `AgentView.jsx`**

Centered profile card: large avatar (72px) + name + role + status badge + description. Details grid below: personality card, tools chips, routing signals chips. Empty state with icon + "Select an agent" prompt when no agent active.

- [ ] **Step 2: Create `AgentView.css`**

Profile centered, cards with `var(--bg-surface)` background, tool chips with `var(--bg-elevated)`, warm styling throughout.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/AgentView/
git commit -m "feat(ui): agent profile view component"
```

---

## Task 9: Polish — Typing Indicator + Right Panel + Final QA

**Files:**
- Modify: `frontend/src/components/ChatDock/TypingIndicator.jsx`
- Modify: `frontend/src/components/ChatDock/TypingIndicator.css` (rewrite)
- Modify: `frontend/src/components/RightPanel/RightPanel.css` (targeted updates)
- Modify: `frontend/src/components/RightPanel/RightPanel.jsx` (label cleanup)

**Interfaces:**
- Consumes: Design tokens from Task 1
- Produces: Polished typing indicator; cohesive inspector panel

- [ ] **Step 1: Rewrite typing indicator to three pulsing dots**

- [ ] **Step 2: Polish RightPanel — remove mechanical labels, soften borders, title-case tabs**

- [ ] **Step 3: Full end-to-end QA**

Verify: warm palette, dual-mode sidebar, sessions CRUD, agent list, agent profile view, empty hero, messages layout, floating input, slash commands, typing dots, inspector panel, light mode, settings + gateway pages.

- [ ] **Step 4: Fix any issues found**

- [ ] **Step 5: Final commit**

```bash
git add -A
git commit -m "feat(ui): complete Grok-inspired redesign with dual-mode sidebar"
```
