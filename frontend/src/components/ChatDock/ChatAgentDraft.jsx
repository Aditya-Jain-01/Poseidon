import React, { useRef, useState } from 'react';
import { draftAgent } from '../../api/agents';
import AgentEditor from '../AgentView/AgentEditor';

export default function ChatAgentDraft() {
  const dialogRef = useRef(null);
  const triggerRef = useRef(null);
  const requestVersion = useRef(0);
  const [description, setDescription] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [generated, setGenerated] = useState(null);

  function closeRequest() {
    requestVersion.current += 1;
    dialogRef.current.close();
    setPending(false);
    triggerRef.current.focus();
  }

  async function generate(event) {
    event.preventDefault();
    if (!description.trim() || pending) return;
    const dialog = dialogRef.current;
    const version = ++requestVersion.current;
    setPending(true);
    setError('');
    try {
      const response = await draftAgent(description.trim());
      if (version !== requestVersion.current || !dialog.isConnected || !dialog.open) return;
      const draft = response?.draft;
      if (typeof draft?.display_name !== 'string' || typeof draft?.personality !== 'string' ||
          !Array.isArray(response.suggested_capabilities)) {
        throw new Error('The model returned an invalid agent draft.');
      }
      closeRequest();
      setGenerated({ ...response, draft: {
        display_name: draft.display_name,
        description: typeof draft.description === 'string' ? draft.description : '',
        personality: draft.personality,
      } });
    } catch (failure) {
      if (version === requestVersion.current && dialog.isConnected && dialog.open) setError(failure.message || 'Could not generate a draft.');
    } finally {
      if (version === requestVersion.current) setPending(false);
    }
  }

  return <>
    <button ref={triggerRef} type="button" className="input-model-btn" onClick={() => {
      dialogRef.current.showModal();
      dialogRef.current.querySelector('textarea').focus();
    }}>Draft agent</button>
    <dialog ref={dialogRef} className="agent-dialog" aria-label="Draft an agent"
      onCancel={(event) => { event.preventDefault(); closeRequest(); }}>
      <form onSubmit={generate}>
        <div className="agent-dialog-head"><h2>Draft an agent</h2></div>
        <div className="agent-dialog-body">
          <label className="agent-field">What should the agent do?
            <textarea required maxLength={2000} value={description}
              onChange={(event) => setDescription(event.target.value)} />
          </label>
          {error && <p role="alert">{error}</p>}
        </div>
        <div className="agent-dialog-actions">
          <button type="button" className="agent-button-secondary" onClick={closeRequest}>Cancel</button>
          <button type="submit" className="agent-button-primary" disabled={pending || !description.trim()}>
            {pending ? 'Generating...' : 'Generate draft'}
          </button>
        </div>
      </form>
    </dialog>
    {generated && <AgentEditor draft={generated.draft} suggestions={generated.suggested_capabilities}
      onClose={() => setGenerated(null)} />}
  </>;
}
