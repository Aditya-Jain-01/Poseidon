import React, { useEffect, useState } from 'react';
import { Activity, ArrowRight, Bot, Plus, RefreshCw, Settings2 } from 'lucide-react';
import { fetchToolCatalog } from '../../api/agents';
import { useAgents } from '../../context/AgentContext';
import AgentEditor from './AgentEditor';
import './AgentView.css';

function agentStatus(health) {
  if (!health) return { label: 'Not checked', tone: 'unknown' };
  if (health.status === 'online') return { label: 'Connected', tone: 'online' };
  if (health.status === 'checking') return { label: 'Checking', tone: 'checking' };
  return { label: 'Unavailable', tone: 'offline' };
}

function AgentAvatar({ agent, large = false }) {
  return <span className={`agent-avatar${large ? ' agent-avatar-large' : ''}`}
    style={{ backgroundColor: agent.color || '#557b69' }} aria-hidden="true">
    {agent.avatar || agent.display_name?.[0]?.toUpperCase() || 'A'}
  </span>;
}

export default function AgentView() {
  const { agents, activeAgent, setActiveAgentId, healthStatus, llmSettings, checkAgentHealth,
    testAllConnections, isLoading, error } = useAgents();
  const [catalog, setCatalog] = useState([]);
  const [catalogError, setCatalogError] = useState('');
  const [editorAgent, setEditorAgent] = useState(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [copy, setCopy] = useState(null);

  useEffect(() => {
    let active = true;
    fetchToolCatalog().then((tools) => { if (active) setCatalog(tools); })
      .catch(() => { if (active) setCatalogError('Tool catalog could not be loaded.'); });
    return () => { active = false; };
  }, []);

  const selected = activeAgent || agents[0];
  const selectedHealth = selected ? healthStatus[selected.id] : null;
  const selectedStatus = agentStatus(selectedHealth);
  const selectedModel = selected
    ? selectedHealth?.model || llmSettings?.agent_overrides?.[selected.id]?.model || llmSettings?.agents?.[selected.id]?.model || 'Not configured'
    : 'Not configured';
  const catalogById = Object.fromEntries(catalog.map((tool) => [tool.id, tool]));

  function openEditor(agent = null) {
    setCopy(null);
    setEditorAgent(agent);
    setEditorOpen(true);
  }

  return <main className="agent-view">
    <div className="agent-view-content">
      <header className="agent-page-head">
        <div><span className="agent-kicker">POSEIDON / AGENTS</span><h1>Your agents</h1><p>Choose a specialist or create one for a specific job.</p></div>
        <button type="button" className="agent-button-primary agent-create" onClick={() => openEditor()} disabled={isLoading}><Plus size={17} /> Create agent</button>
      </header>

      {error && <p className="agent-dashboard-error" role="alert">{error}</p>}
      {catalogError && <p className="agent-dashboard-error" role="status">{catalogError}</p>}

      {agents.length === 0 ? <section className="agent-empty"><Bot size={32} /><h2>{isLoading ? 'Loading agents…' : 'No agents yet'}</h2><p>{isLoading ? 'Reading local agent profiles.' : 'Create an agent to give it a name, instructions, and tools.'}</p></section> : <>
        <div className="agent-list-heading"><h2>Available agents <span>{agents.length}</span></h2><button type="button" onClick={testAllConnections} disabled={isLoading}><RefreshCw size={15} /> Check connections</button></div>
        <div className="agent-card-grid" aria-label="Available agents">
          {agents.map((agent) => {
            const status = agentStatus(healthStatus[agent.id]);
            return <button type="button" key={agent.id} className={`agent-card${selected?.id === agent.id ? ' selected' : ''}`} onClick={() => setActiveAgentId(agent.id)} aria-pressed={selected?.id === agent.id}>
              <div className="agent-card-top"><AgentAvatar agent={agent} /><span className={`agent-health agent-health-${status.tone}`}><i />{status.label}</span></div>
              <strong>{agent.display_name || agent.id}</strong><p>{agent.description || agent.role || 'Custom agent'}</p>
              <div className="agent-card-foot"><span>{agent.is_prebuilt ? 'Built in' : 'Custom'} · {agent.tools?.length || 0} tools</span><ArrowRight size={16} /></div>
            </button>;
          })}
        </div>

        {selected && <section className="agent-detail" aria-label={`${selected.display_name} details`}>
          <div className="agent-detail-head"><div className="agent-detail-identity"><AgentAvatar agent={selected} large /><div><span className="agent-kicker">SELECTED AGENT</span><h2>{selected.display_name || selected.id}</h2><p>{selected.role || 'Agent'}</p></div></div><div className="agent-detail-actions"><button type="button" className="agent-button-secondary" onClick={() => checkAgentHealth(selected.id)} disabled={selectedStatus.tone === 'checking'}><Activity size={16} /> Test connection</button><button type="button" className="agent-button-secondary" onClick={() => openEditor(selected)}><Settings2 size={16} /> Edit profile</button><button type="button" className="agent-button-secondary" onClick={() => { openEditor(); setCopy(selected); }}>Duplicate</button></div></div>
          <div className="agent-detail-grid">
            <div className="agent-detail-main"><h3>Purpose</h3><p>{selected.description || 'No description yet.'}</p><h3>Instructions</h3><pre className="agent-instructions">{selected.personality || 'No instructions yet.'}</pre></div>
            <aside className="agent-detail-meta"><div><span>Model</span><strong>{selectedModel}</strong></div><div><span>Connection</span><strong>{selectedStatus.label}</strong>{selectedHealth?.message && <small>{selectedHealth.message}</small>}</div><div><span>Tools</span><strong>{selected.tools?.length || 0} assigned</strong><div className="agent-tool-tags">{selected.tools?.map((id) => <span key={id} title={id}>{catalogById[id]?.label || id}</span>)}</div></div><div><span>Routing signals</span><strong>{selected.routing_signals?.length || 0} configured</strong></div></aside>
          </div>
        </section>}
      </>}
    </div>
    {editorOpen && <AgentEditor agent={editorAgent} draft={copy} onClose={() => setEditorOpen(false)} />}
  </main>;
}
