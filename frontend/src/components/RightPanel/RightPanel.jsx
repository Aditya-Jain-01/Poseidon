import React, { useEffect, useRef } from 'react';
import { 
  X, 
  Brain, 
  Layers, 
  Activity, 
  Terminal, 
  CheckCircle2, 
  AlertTriangle,
  Calendar,
  FileText
} from 'lucide-react';
import { useChat } from '../../context/ChatContext';
import { useHealth } from '../../context/HealthContext';
import ArchitectureMap from '../ArchitectureMap/ArchitectureMap';
import './RightPanel.css';

export function RightPanel({ isCollapsed, onToggleCollapse, width, resizeHandlers }) {
  const { messages, isLoading, selectedTurn, overviewTab, setOverviewTab,
    teamRun, teamRunId, stopTeamRun } = useChat();
  const { isConnected, modelName } = useHealth();
  const closeButton = useRef(null);
  const showingTeam = overviewTab === 'team' && Boolean(teamRunId);
  useEffect(() => {
    if (!isCollapsed && showingTeam) closeButton.current?.focus();
  }, [isCollapsed, showingTeam]);
  function closeInspector() {
    onToggleCollapse();
    if (showingTeam) document.getElementById('team-activity-trigger')?.focus();
  }

  // Derive active tab from overviewTab to eliminate duplicated state and cascading renders
  const activeTab = showingTeam ? 'team' : overviewTab === 'topology'
    ? 'topology'
    : overviewTab === 'telemetry' || overviewTab === 'status'
      ? 'telemetry'
      : 'turn';

  const handleTabClick = (tab) => {
    if (setOverviewTab) setOverviewTab(tab);
  };

  // Find latest agent message if none specifically selected
  const displayTurn = selectedTurn || messages.slice().reverse().find((m) => m.role === 'agent');

  const mem = displayTurn?.memoryContext || {
    semantic_facts: [],
    episodic_events: [],
    procedural_skills: [],
  };

  const trajectory = displayTurn?.trajectory || [];

  // Derive topology from the selected run instead of cycling decorative nodes.
  const activeNodeSet = new Set();
  if (displayTurn?.runId || isLoading) {
    activeNodeSet.add('gateway');
    activeNodeSet.add('harness');
  }
  if (isLoading) activeNodeSet.add('agent');

  trajectory.forEach((step) => {
    const type = String(step.step_type || '').toLowerCase();
    if (type === 'route') {
      activeNodeSet.add('gateway');
      activeNodeSet.add('harness');
    }
    if (type === 'agent') activeNodeSet.add('agent');
    if (['tool_executed', 'approval_requested', 'suspicious_note_escalated'].includes(type)) {
      activeNodeSet.add('tools');
    }
    if (['approval_requested', 'suspicious_note_escalated', 'limit'].includes(type)) {
      activeNodeSet.add('llmops');
    }
    if (type.includes('consolidat') || type.includes('summar')) {
      activeNodeSet.add('summarizer');
    }
  });

  if (displayTurn?.content && trajectory.length === 0) activeNodeSet.add('agent');
  if ((mem.semantic_facts?.length || 0) > 0) activeNodeSet.add('semantic');
  if ((mem.episodic_events?.length || 0) > 0) activeNodeSet.add('episodic');
  if ((mem.procedural_skills?.length || 0) > 0) activeNodeSet.add('procedural');

  const activeNodes = [...activeNodeSet];
  const topologyToolNames = [...new Set(
    trajectory
      .filter((step) => ['tool_executed', 'approval_requested', 'suspicious_note_escalated'].includes(step.step_type))
      .map((step) => step.tool_name)
      .filter(Boolean)
  )];
  const activePaths = [
    activeNodeSet.has('gateway') && activeNodeSet.has('harness') ? 'gateway-harness' : null,
    activeNodeSet.has('agent') && activeNodeSet.has('tools') ? 'agent-tools' : null,
    activeNodeSet.has('procedural') ? 'harness-procedural' : null,
    activeNodeSet.has('semantic') ? 'harness-semantic' : null,
    activeNodeSet.has('episodic') ? 'harness-episodic' : null,
    activeNodeSet.has('summarizer') && activeNodeSet.has('semantic') ? 'semantic-summarizer' : null,
    activeNodeSet.has('summarizer') && activeNodeSet.has('episodic') ? 'episodic-summarizer' : null,
  ].filter(Boolean);

  if (isCollapsed) return null;

  return (
    <aside className="right-panel" style={{ width: width ? `${width}px` : undefined }}
      onKeyDown={(event) => { if (event.key === 'Escape') closeInspector(); }}>
      {/* Resizable Drag Handle / Slider */}
      <div 
        className="right-panel-resize-handle" 
        role="separator"
        tabIndex={0}
        aria-label="Resize inspector"
        aria-orientation="vertical"
        aria-valuenow={width}
        aria-valuemin={280}
        aria-valuemax={850}
        {...resizeHandlers}
        title="Drag to resize Inspector window"
      />

      {/* Header */}
      <div className="right-panel-header">
        <div className="right-header-title">
          <h3>Inspector</h3>
          <span className="panel-badge">{activeTab.toUpperCase()}</span>
        </div>

        <div className="right-header-actions">
          <button ref={closeButton} className="icon-action-btn" onClick={closeInspector} title="Close Inspector">
            <X size={15} />
          </button>
        </div>
      </div>

      {/* Tab Navigation */}
      <div className="inspector-tabs-bar">
        {teamRunId && <button type="button" className={`inspector-tab-item ${showingTeam ? 'active' : ''}`}
          onClick={() => handleTabClick('team')}>Team activity</button>}
        <button
          type="button"
          className={`inspector-tab-item ${activeTab === 'turn' ? 'active' : ''}`}
          onClick={() => handleTabClick('turn')}
        >
          <Brain size={13} />
          <span>Turn</span>
        </button>
        <button
          type="button"
          className={`inspector-tab-item ${activeTab === 'topology' ? 'active' : ''}`}
          onClick={() => handleTabClick('topology')}
        >
          <Layers size={13} />
          <span>Topology</span>
        </button>
        <button
          type="button"
          className={`inspector-tab-item ${activeTab === 'telemetry' ? 'active' : ''}`}
          onClick={() => handleTabClick('telemetry')}
        >
          <Activity size={13} />
          <span>Telemetry</span>
        </button>
      </div>

      {/* Content Area */}
      <div className="right-panel-content">
        {showingTeam && <section className="team-activity" aria-label="Team activity">
          <p role="status">{teamRun?.status.replaceAll('_', ' ') || 'Loading team activity'}</p>
          {teamRun && ['queued', 'running', 'awaiting_approval', 'cancel_requested'].includes(teamRun.status) &&
            <button type="button" className="inspector-tab-item" onClick={stopTeamRun}
              disabled={teamRun.status === 'cancel_requested'}>Stop run</button>}
          {teamRun?.error && <p role="alert">{teamRun.error}</p>}
          {teamRun?.children.map((child) => <details key={child.task_id}>
            <summary>{child.agent_id} · {child.status.replaceAll('_', ' ')}</summary>
            <p>{child.goal}{child.elapsed_seconds != null && ` · ${child.elapsed_seconds}s`}</p>
            {child.dependency_ids.length > 0 && <p>Depends on {child.dependency_ids.map((id) =>
              teamRun.children.find((task) => task.task_id === id)?.agent_id || id).join(', ')}</p>}
            {child.error && <p>{child.error}</p>}
            {child.milestones.length > 0 && <ul>{child.milestones.map((event, index) =>
              <li key={index}>{event.step_type.replaceAll('_', ' ')}</li>)}</ul>}
            {child.citations.length > 0 && <ul>{child.citations.map((citation) =>
              <li key={citation.excerpt_id}>{citation.source_id}</li>)}</ul>}
          </details>)}
          {teamRun?.receipts?.map((receipt) => <p key={receipt.approval_id}>
            {receipt.effect ? `${receipt.effect.kind} saved: ${receipt.effect.text}` : 'Action declined'}
          </p>)}
        </section>}
        {activeTab === 'turn' && (
          <div className="turn-inspector-view animate-fade-in">
            {displayTurn ? (
              <div className="turn-inspector-body">
                {/* Turn Header */}
                <div className="turn-meta-card">
                  <div className="turn-meta-row">
                    <span className="turn-meta-label">Run ID</span>
                    <span className="turn-meta-val font-mono">{displayTurn.runId || 'none'}</span>
                  </div>
                  <div className="turn-meta-row">
                    <span className="turn-meta-label">Active Agent</span>
                    <span className="turn-meta-val font-mono">{displayTurn.activeAgent || 'poseidon'}</span>
                  </div>
                  <div className="turn-meta-row">
                    <span className="turn-meta-label">Timestamp</span>
                    <span className="turn-meta-val">{new Date(displayTurn.timestamp).toLocaleTimeString()}</span>
                  </div>
                </div>

                {/* Section: Semantic Facts */}
                <div className="inspector-section">
                  <div className="inspector-section-header">
                    <Brain size={13} className="text-ocean-blue" />
                    <span>Semantic Facts Injected ({mem.semantic_facts?.length || 0})</span>
                  </div>
                  {mem.semantic_facts?.length > 0 ? (
                    <ul className="inspector-fact-list">
                      {mem.semantic_facts.map((fact, idx) => (
                        <li key={idx} className="inspector-fact-item">{fact}</li>
                      ))}
                    </ul>
                  ) : (
                    <div className="inspector-empty-block">No semantic facts matched query.</div>
                  )}
                </div>

                {/* Section: Episodic Memory */}
                <div className="inspector-section">
                  <div className="inspector-section-header">
                    <Calendar size={13} className="text-ocean-cyan" />
                    <span>Episodic Memory Recalled ({mem.episodic_events?.length || 0})</span>
                  </div>
                  {mem.episodic_events?.length > 0 ? (
                    <div className="inspector-event-list">
                      {mem.episodic_events.map((ev, idx) => (
                        <div key={idx} className="inspector-event-item">
                          <span className="inspector-event-role">{ev.role}:</span>
                          <span className="inspector-event-text">{ev.content}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="inspector-empty-block">No vector episodic turns retrieved.</div>
                  )}
                </div>

                {/* Section: Procedural Skills */}
                <div className="inspector-section">
                  <div className="inspector-section-header">
                    <FileText size={13} className="text-ocean-sky" />
                    <span>Active Skills ({mem.procedural_skills?.length || 0})</span>
                  </div>
                  {mem.procedural_skills?.length > 0 ? (
                    <div className="inspector-skill-chips">
                      {mem.procedural_skills.map((s, idx) => (
                        <span key={idx} className="inspector-skill-chip">{s}</span>
                      ))}
                    </div>
                  ) : (
                    <div className="inspector-empty-block">No procedural playbooks triggered.</div>
                  )}
                </div>

                {/* Section: Trajectory Steps */}
                <div className="inspector-section">
                  <div className="inspector-section-header">
                    <Terminal size={13} />
                    <span>Execution Trajectory ({trajectory.length} steps)</span>
                  </div>
                  {trajectory.length > 0 ? (
                    <div className="inspector-trajectory-list">
                      {trajectory.map((step, idx) => (
                        <div key={idx} className="inspector-trajectory-step">
                          <div className="step-header">
                            <span className="step-num">#{idx + 1}</span>
                            <span className="step-type">{step.step_type}</span>
                            {step.risk_level && (
                              <span className={`step-risk risk-${step.risk_level}`}>{step.risk_level}</span>
                            )}
                          </div>
                          {step.tool_name && (
                            <div className="step-tool">tool: <code>{step.tool_name}</code></div>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="inspector-empty-block">Single-turn direct generation (0 tools).</div>
                  )}
                </div>
              </div>
            ) : (
              <div className="inspector-no-turn">
                <Brain size={32} />
                <p>Send a message or select a turn to inspect retrieved memory slices.</p>
              </div>
            )}
          </div>
        )}

        {activeTab === 'topology' && (
          <div className="topology-tab-view animate-fade-in">
            <p className="tab-hint">
              {displayTurn
                ? 'Highlighted nodes participated in the selected run.'
                : isLoading
                  ? 'Showing the currently known request path.'
                  : 'Select or run a turn to inspect its execution path.'}
            </p>
            <div className="topology-wrapper">
              <ArchitectureMap
                activeNodes={activeNodes}
                activePaths={activePaths}
                modelName={modelName}
                agentName={displayTurn?.activeAgent || 'poseidon'}
                toolNames={topologyToolNames}
              />
            </div>
          </div>
        )}

        {activeTab === 'telemetry' && (
          <div className="telemetry-tab-view animate-fade-in">
            <div className="telemetry-card">
              <div className="telemetry-item">
                <span className="telemetry-label">LLM Service</span>
                <span className="telemetry-value">
                  {isConnected ? (
                    <span className="status-online"><CheckCircle2 size={12} /> Connected</span>
                  ) : (
                    <span className="status-offline"><AlertTriangle size={12} /> Offline</span>
                  )}
                </span>
              </div>
              <div className="telemetry-item">
                <span className="telemetry-label">Active Model</span>
                <span className="telemetry-value font-mono">{modelName || 'llama3.2'}</span>
              </div>
              <div className="telemetry-item">
                <span className="telemetry-label">Cognitive Memory</span>
                <span className="telemetry-value">4 Tiers Active</span>
              </div>
              <div className="telemetry-item">
                <span className="telemetry-label">Sandbox Engine</span>
                <span className="telemetry-value">SandboxGuard In-Process</span>
              </div>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}

export default RightPanel;
