import React, { useEffect, useRef, useState } from 'react';
import { Activity, Bot, Plus, RefreshCw, Settings2, X } from 'lucide-react';
import { fetchToolCatalog } from '../../api/agents';
import { useAgents } from '../../context/AgentContext';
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

function AgentEditor({ agent, catalog, onClose, onSave, saving }) {
  const editing = Boolean(agent);
  const [name, setName] = useState(agent?.display_name || '');
  const [description, setDescription] = useState(agent?.description || '');
  const [instructions, setInstructions] = useState(agent?.personality || '');
  const [modelPreset, setModelPreset] = useState(agent?.model_preset || 'local');
  const [tools, setTools] = useState(agent?.tools || []);
  const [brainMode, setBrainMode] = useState(agent?.knowledge_grants?.brain?.mode || 'none');
  const [formError, setFormError] = useState('');

  function toggleTool(id) {
    setTools((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id]);
  }

  async function submit(event) {
    event.preventDefault();
    setFormError('');
    try {
      await onSave({ display_name: name.trim(), description: description.trim(), personality: instructions.trim(), model_preset: modelPreset, tools,
        ...(brainMode !== (agent?.knowledge_grants?.brain?.mode || 'none') && {
          knowledge_grants: { ...agent?.knowledge_grants, brain: { mode: brainMode, source_ids: [] } },
        }),
      });
      onClose();
    } catch (error) {
      setFormError(error.message || 'Could not save agent.');
    }
  }

  return <div className="agent-dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="agent-dialog" role="dialog" aria-modal="true" aria-labelledby="agent-dialog-title">
      <div className="agent-dialog-head">
        <div><span className="agent-kicker">AGENT PROFILE</span><h2 id="agent-dialog-title">{editing ? `Edit ${agent.display_name}` : 'Create an agent'}</h2></div>
        <button type="button" className="agent-icon-button" onClick={onClose} aria-label="Close editor"><X size={18} /></button>
      </div>
      <form onSubmit={submit}>
        <div className="agent-dialog-body">
          <label className="agent-field">Name<input autoFocus required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} placeholder="Study Coach" /></label>
          <label className="agent-field">What does this agent do?<input maxLength={500} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Helps me study from my notes" /></label>
          <label className="agent-field">Instructions<textarea required maxLength={20000} rows={5} value={instructions} onChange={(event) => setInstructions(event.target.value)} placeholder="Describe its role, working style, and limits." /></label>
          <label className="agent-field">Model source<select value={modelPreset} onChange={(event) => setModelPreset(event.target.value)}>
            <option value="local">Local model</option><option value="env">Environment default</option>
            <option value="cloud_free">Configured cloud model</option><option value="cloud_paid">Configured paid model</option>
            <option value="custom">Custom endpoint</option>
          </select></label>
          <label className="agent-field">Brain access for assignments<select value={brainMode} onChange={(event) => setBrainMode(event.target.value)}>
            <option value="none">No notes</option>
            {agent?.knowledge_grants?.brain?.mode === 'selected' && <option value="selected" disabled>Existing selected notes</option>}
            <option value="all_owned">Allow selection from my indexed notes</option>
          </select></label>
          <fieldset className="agent-tool-fieldset">
            <legend>Tools <span>Choose only what this agent needs</span></legend>
            {catalog.length === 0 && <p className="agent-form-note">Tool catalog unavailable. You can save the agent without tools.</p>}
            <div className="agent-tool-options">{catalog.map((tool) => <label key={tool.id} className={`agent-tool-option${tool.available ? '' : ' unavailable'}`}>
              <input type="checkbox" checked={tools.includes(tool.id)} disabled={!tool.available} onChange={() => toggleTool(tool.id)} />
              <span><strong>{tool.label}</strong><small>{tool.description}</small></span>
              <em>{tool.available ? tool.access : 'Unavailable'}</em>
            </label>)}</div>
          </fieldset>
          {formError && <p className="agent-form-error" role="alert">{formError}</p>}
        </div>
        <div className="agent-dialog-actions"><button type="button" className="agent-button-secondary" onClick={onClose}>Cancel</button><button type="submit" className="agent-button-primary" disabled={saving}>{saving ? 'Saving…' : editing ? 'Save changes' : 'Create agent'}</button></div>
      </form>
    </section>
  </div>;
}

export default function AgentView({ onGiveTask, onChat, chatBusy = false }) {
  const { agents, setActiveAgentId, healthStatus, llmSettings, checkAgentHealth,
    testAllConnections, createAgent, updateAgent, isLoading, error } = useAgents();
  const [catalog, setCatalog] = useState([]);
  const [catalogError, setCatalogError] = useState('');
  const [editorAgent, setEditorAgent] = useState(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    fetchToolCatalog().then((tools) => { if (active) setCatalog(tools); })
      .catch(() => { if (active) setCatalogError('Tool catalog could not be loaded.'); });
    return () => { active = false; };
  }, []);

  const [detailsId, setDetailsId] = useState(null);
  const detailRef = useRef(null);
  const selected = agents.find((agent) => agent.id === detailsId);
  useEffect(() => {
    if (detailsId) detailRef.current?.scrollIntoView?.({ block: 'nearest' });
  }, [detailsId]);
  const selectedHealth = selected ? healthStatus[selected.id] : null;
  const selectedStatus = agentStatus(selectedHealth);
  const selectedModel = selected
    ? selectedHealth?.model || llmSettings?.agent_overrides?.[selected.id]?.model || llmSettings?.agents?.[selected.id]?.model || 'Not configured'
    : 'Not configured';
  const catalogById = Object.fromEntries(catalog.map((tool) => [tool.id, tool]));

  function openEditor(agent = null) {
    setEditorAgent(agent);
    setEditorOpen(true);
  }

  async function saveAgent(payload) {
    setSaving(true);
    try {
      if (editorAgent) await updateAgent(editorAgent.id, { ...payload, revision: editorAgent.revision });
      else {
        const created = await createAgent(payload);
        setActiveAgentId(created.id);
      }
    } finally { setSaving(false); }
  }

  return <main className="agent-view">
    <div className="agent-view-content">
      <header className="agent-page-head">
        <div><h1>Agents</h1><p>Choose an agent for a chat or a Brain assignment.</p></div>
        <button type="button" className="agent-button-primary agent-create" onClick={() => openEditor()} disabled={isLoading}><Plus size={17} /> New agent</button>
      </header>

      {error && <p className="agent-dashboard-error" role="alert">{error}</p>}
      {catalogError && <p className="agent-dashboard-error" role="status">{catalogError}</p>}

      {agents.length === 0 ? <section className="agent-empty"><Bot size={32} /><h2>{isLoading ? 'Loading agents…' : 'No agents yet'}</h2><p>{isLoading ? 'Reading local agent profiles.' : 'Create an agent to give it a name, instructions, and tools.'}</p></section> : <>
        <div className="agent-card-grid" aria-label="Available agents">
          {agents.map((agent) => {
            const status = agentStatus(healthStatus[agent.id]);
            const name = agent.display_name || agent.id;
            const model = healthStatus[agent.id]?.model || llmSettings?.agent_overrides?.[agent.id]?.model || llmSettings?.agents?.[agent.id]?.model;
            return <div key={agent.id} className="agent-card-entry"><button type="button" className={`agent-card${selected?.id === agent.id ? ' selected' : ''}`}
              aria-label={`Details for ${name}`} aria-expanded={selected?.id === agent.id}
              onClick={() => {
                setActiveAgentId(agent.id);
                setDetailsId((id) => id === agent.id ? null : agent.id);
              }}>
              <div className="agent-card-top"><AgentAvatar agent={agent} /><div><strong>{name}</strong><small>{agent.role || 'Agent'}</small></div><span className={`agent-health agent-health-${status.tone}`}><i />{status.label}</span></div>
              <p>{agent.description || 'No description yet.'}</p>
              <div className="agent-card-foot"><span>{model || 'Model not set'} · {agent.tools?.length || 0} tools</span></div>
            </button>
              <div className="agent-card-actions">
                {onChat && <button type="button" className="agent-button-secondary" aria-label={`Chat with ${name}`}
                  disabled={agent.enabled === false || chatBusy} onClick={() => onChat(agent.id)}>Chat</button>}
                {onGiveTask && <button type="button" aria-label={`Review Brain notes with ${name}`} disabled={agent.enabled === false}
                  onClick={() => onGiveTask(agent.id)}>Brain</button>}
              </div>
            </div>;
          })}
        </div>

        {selected && <section ref={detailRef} className="agent-detail" aria-label={`${selected.display_name} details`}>
          <div className="agent-detail-head"><div className="agent-detail-identity"><AgentAvatar agent={selected} large /><div><span className="agent-kicker">SELECTED AGENT</span><h2>{selected.display_name || selected.id}</h2><p>{selected.role || 'Agent'}</p></div></div><div className="agent-detail-actions"><button type="button" className="agent-button-secondary" onClick={() => checkAgentHealth(selected.id)} disabled={selectedStatus.tone === 'checking'}><Activity size={16} /> Test connection</button><button type="button" className="agent-button-secondary" onClick={() => openEditor(selected)}><Settings2 size={16} /> Edit profile</button></div></div>
          <div className="agent-detail-grid">
            <div className="agent-detail-main"><h3>Purpose</h3><p>{selected.description || 'No description yet.'}</p><h3>Instructions</h3><pre className="agent-instructions">{selected.personality || 'No instructions yet.'}</pre></div>
            <aside className="agent-detail-meta"><div><span>Model</span><strong>{selectedModel}</strong></div><div><span>Connection</span><strong>{selectedStatus.label}</strong>{selectedHealth?.message && <small>{selectedHealth.message}</small>}</div><div><span>Tools</span><strong>{selected.tools?.length || 0} assigned</strong><div className="agent-tool-tags">{selected.tools?.map((id) => <span key={id} title={id}>{catalogById[id]?.label || id}</span>)}</div></div><div><span>Routing signals</span><strong>{selected.routing_signals?.length || 0} configured</strong></div></aside>
          </div>
        </section>}
        <div className="agent-list-heading agent-connection-actions"><button type="button" onClick={testAllConnections} disabled={isLoading}><RefreshCw size={15} /> Check connections</button></div>
      </>}
    </div>
    {editorOpen && <AgentEditor key={editorAgent?.id || 'new'} agent={editorAgent} catalog={catalog} saving={saving} onSave={saveAgent} onClose={() => setEditorOpen(false)} />}
  </main>;
}
