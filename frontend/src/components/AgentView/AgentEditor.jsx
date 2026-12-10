import React, { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { fetchAgent, fetchToolCatalog, previewAgent } from '../../api/agents';
import { fetchBrainGraph } from '../../api/brain';
import { useAgents } from '../../context/AgentContext';
import './AgentView.css';

const emptyGrants = { brain: { mode: 'none', source_ids: [] }, facts: false, episodes: false };

export default function AgentEditor({ agent, draft, suggestions = [], onClose }) {
  const { createAgent, updateAgent, setActiveAgentId } = useAgents();
  const [profile, setProfile] = useState(agent);
  const initial = agent || draft;
  const editing = Boolean(profile);
  const [catalog, setCatalog] = useState([]);
  const [sources, setSources] = useState([]);
  const [sourceError, setSourceError] = useState(false);
  const [saving, setSaving] = useState('');
  const [conflict, setConflict] = useState(false);
  const [grants, setGrants] = useState(initial?.knowledge_grants || emptyGrants);
  const [question, setQuestion] = useState('');
  const [preview, setPreview] = useState(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState('');
  const dialogRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    const focus = document.activeElement;
    if (dialog.showModal) dialog.showModal();
    else dialog.setAttribute('open', '');
    dialog.querySelector('input')?.focus();
    return () => {
      if (dialog.open && dialog.close) dialog.close();
      focus?.focus();
    };
  }, []);

  useEffect(() => {
    let active = true;
    fetchToolCatalog().then((items) => { if (active) setCatalog(items); }).catch(() => {});
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (grants.brain.mode !== 'selected') return;
    let active = true;
    fetchBrainGraph().then((graph) => {
      if (active) {
        setSources(graph.sources || []);
        setSourceError(false);
      }
    }).catch(() => { if (active) setSourceError(true); });
    return () => { active = false; };
  }, [grants.brain.mode]);

  const [name, setName] = useState(initial?.display_name || '');
  const [description, setDescription] = useState(initial?.description || '');
  const [instructions, setInstructions] = useState(initial?.personality || '');
  const [modelPreset, setModelPreset] = useState(initial?.model_preset || 'local');
  const [tools, setTools] = useState(agent?.tools || draft?.tools?.filter((id) => id !== '*') || []);
  const [formError, setFormError] = useState('');

  function toggleTool(id) {
    setTools((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id]);
  }

  function definition() {
    if (!name.trim() || !instructions.trim()) throw new Error('Enter a name and instructions.');
    if (grants.brain.mode === 'selected' && !grants.brain.source_ids.length) {
      throw new Error('Select at least one Brain source.');
    }
    return { display_name: name.trim(), description: description.trim(), personality: instructions.trim(),
      model_preset: modelPreset, tools, knowledge_grants: grants };
  }

  async function save(action) {
    setFormError('');
    setConflict(false);
    setSaving(action);
    try {
      const payload = definition();
      const saved = profile
        ? await updateAgent(profile.id, { ...payload, revision: profile.revision,
          ...(action === 'enable' && { enabled: true }),
          ...(action === 'delegate' && { delegatable: !profile.delegatable }) })
        : await createAgent({ ...payload, enabled: false, delegatable: false });
      setProfile(saved);
      if (!profile) setActiveAgentId(saved.id);
      if (action === 'save') onClose();
    } catch (error) {
      setConflict(Boolean(profile && error.status === 409 && /changed|reload/i.test(error.message)));
      setFormError(error.message || 'Could not save agent.');
    } finally {
      setSaving('');
    }
  }

  async function reload() {
    setSaving('reload');
    try {
      const latest = await fetchAgent(profile.id);
      setProfile(latest);
      setName(latest.display_name);
      setDescription(latest.description || '');
      setInstructions(latest.personality || '');
      setModelPreset(latest.model_preset);
      setTools(latest.tools);
      setGrants(latest.knowledge_grants || emptyGrants);
      setConflict(false);
      setFormError('');
    } catch (error) {
      setFormError(error.message);
    } finally {
      setSaving('');
    }
  }

  async function runPreview() {
    setPreviewError('');
    setPreview(null);
    setPreviewing(true);
    try {
      setPreview(await previewAgent(definition(), question.trim()));
    } catch (error) {
      setPreviewError(error.message);
    } finally {
      setPreviewing(false);
    }
  }

  return <dialog ref={dialogRef} className="agent-dialog" aria-labelledby="agent-dialog-title"
    onCancel={(event) => { event.stopPropagation(); event.preventDefault(); onClose(); }}>
      <div className="agent-dialog-head">
        <div><span className="agent-kicker">AGENT PROFILE</span><h2 id="agent-dialog-title">{editing ? `Edit ${profile.display_name}` : 'Create an agent'}</h2></div>
        <button type="button" className="agent-icon-button" onClick={onClose} aria-label="Close editor"><X size={18} /></button>
      </div>
      <form onSubmit={(event) => { event.preventDefault(); save('save'); }}>
        <div className="agent-dialog-body">
          <label className="agent-field">Name<input required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} placeholder="Study Coach" /></label>
          <label className="agent-field">What does this agent do?<input maxLength={500} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Helps me study from my notes" /></label>
          <label className="agent-field">Instructions<textarea required maxLength={20000} rows={5} value={instructions} onChange={(event) => setInstructions(event.target.value)} placeholder="Describe its role, working style, and limits." /></label>
          <label className="agent-field">Model source<select value={modelPreset} onChange={(event) => setModelPreset(event.target.value)}>
            <option value="local">Local model</option><option value="env">Environment default</option>
            <option value="cloud_free">Configured cloud model</option><option value="cloud_paid">Configured paid model</option>
            <option value="custom">Custom endpoint</option>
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
          {suggestions.length > 0 && <p>Suggested tools: {suggestions.map((id) =>
            catalog.find((tool) => tool.id === id && tool.available)?.label || `${id} (unavailable)`).join(', ')}. Use the tool checkboxes to grant them.</p>}
          <fieldset className="agent-tool-fieldset">
            <legend>Knowledge access</legend>
            <label className="agent-field">Brain sources<select value={grants.brain.mode} onChange={(event) =>
              setGrants({ ...grants, brain: { mode: event.target.value, source_ids: [] } })}>
              <option value="none">None</option><option value="selected">Select sources</option>
              <option value="all_owned">All my Brain sources</option>
            </select></label>
            {grants.brain.mode === 'selected' && <div className="agent-tool-options">
              {sourceError && <p role="status">Brain sources could not be loaded.</p>}
              {[...new Set([...sources.map((source) => source.id), ...grants.brain.source_ids])].map((id) => <label key={id}>
                <input type="checkbox" checked={grants.brain.source_ids.includes(id)} onChange={(event) =>
                  setGrants({ ...grants, brain: { ...grants.brain, source_ids: event.target.checked
                    ? [...grants.brain.source_ids, id] : grants.brain.source_ids.filter((source) => source !== id) } })} /> {sources.find((source) => source.id === id)?.path || id}
              </label>)}
            </div>}
            <label><input type="checkbox" checked={grants.facts} onChange={(event) =>
              setGrants({ ...grants, facts: event.target.checked })} /> Facts</label>
            <label><input type="checkbox" checked={grants.episodes} onChange={(event) =>
              setGrants({ ...grants, episodes: event.target.checked })} /> Episodic memory</label>
          </fieldset>
          <label className="agent-field">Preview question<input value={question} maxLength={2000}
            onChange={(event) => setQuestion(event.target.value)} /></label>
          <button type="button" className="agent-button-secondary" onClick={runPreview}
            disabled={!question.trim() || previewing}>{previewing ? 'Running preview?' : 'Preview'}</button>
          {previewError && <p role="alert">{previewError}</p>}
          {preview && <section aria-label="Preview result">
            <p>{preview.answer}</p>
            {preview.citations?.length > 0 && <ul>{preview.citations.map((ref) =>
              <li key={ref.excerpt_id}>{ref.source_id}</li>)}</ul>}
            {preview.tool_activity?.length > 0 && <ul>{preview.tool_activity.map((item, index) =>
              <li key={index}>{item.tool} ? {item.status}</li>)}</ul>}
          </section>}
          {formError && <p className="agent-form-error" role="alert">{formError}</p>}
          {conflict && <button type="button" className="agent-button-secondary" disabled={Boolean(saving)} onClick={reload}>Load latest revision</button>}
        </div>
        <div className="agent-dialog-actions">
          <button type="button" className="agent-button-secondary" onClick={onClose}>Cancel</button>
          {profile && !profile.enabled && <button type="button" className="agent-button-secondary"
            disabled={Boolean(saving) || conflict} onClick={() => save('enable')}>Enable</button>}
          {profile?.enabled && !profile.is_prebuilt && <button type="button" className="agent-button-secondary"
            disabled={Boolean(saving) || conflict} aria-pressed={profile.delegatable}
            onClick={() => save('delegate')}>{profile.delegatable ? 'Turn off delegation' : 'Allow delegation'}</button>}
          <button type="submit" className="agent-button-primary" disabled={Boolean(saving) || conflict}>
            {saving === 'save' ? 'Saving?' : editing ? 'Save changes' : 'Save draft'}
          </button>
        </div>
      </form>
    </dialog>;
}
