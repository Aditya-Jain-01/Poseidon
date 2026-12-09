import React, { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../../api/client';
import { useAgents } from '../../context/AgentContext';

function AssignmentThread({ agentId, agentName, onBack }) {
  const [thread, setThread] = useState(null);
  const [notes, setNotes] = useState([]);
  const [selected, setSelected] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [question, setQuestion] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const [loading, setLoading] = useState(true);
  const path = `/agents/${encodeURIComponent(agentId)}/assignments`;

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([api(`${path}/sources`, { signal: controller.signal }), api(path, { signal: controller.signal })])
      .then(([sources, history]) => {
        if (controller.signal.aborted) return;
        setNotes(sources);
        setAssignments(history);
      })
      .catch((err) => { if (!controller.signal.aborted) setError(err.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [path]);

  function openThread(id) {
    setThread(id);
    setSelected(assignments.find((item) => item.thread_id === id && item.source_ids)?.source_ids || []);
    setQuestion('');
    setError('');
  }

  async function submit(event) {
    event.preventDefault();
    if (sending || question.trim().length < 3 || !selected.length) return;
    const threadId = thread || crypto.randomUUID();
    setThread(threadId);
    setSending(true);
    setError('');
    try {
      const item = await api(path, { method: 'POST', timeout: 80000, body: {
        id: crypto.randomUUID(), thread_id: threadId, question: question.trim(), source_ids: selected,
      } });
      setAssignments((current) => [item, ...current.filter((entry) => entry.id !== item.id)]);
      if (item.status === 'completed') setQuestion('');
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  }

  const threads = [...new Map(assignments.filter((item) => item.question).slice().reverse()
    .map((item) => [item.thread_id, item])).values()].reverse();
  const turns = assignments.filter((item) => item.thread_id === thread).reverse();

  return <div className="agent-view"><div className="agent-view-content">
    <section className="agent-detail">
      <button type="button" className="agent-button-secondary" onClick={onBack}>Back to Agents</button>
      <h1>{agentName}</h1>
      <label className="agent-field">Assignment thread<select value={thread || ''} disabled={sending} onChange={(e) => openThread(e.target.value || null)}>
        <option value="">New assignment</option>
        {thread && !threads.some((item) => item.thread_id === thread) && <option value={thread}>Current assignment</option>}
        {threads.map((item) => <option key={item.thread_id} value={item.thread_id}>{item.question.slice(0, 90)}</option>)}
      </select></label>
      {turns.map((item) => <article key={item.id}>
        {item.question && <h3>{item.question}</h3>}
        {item.result ? <>
          <p className="assignment-answer">{item.result.answer}</p>
          {item.result.sources.map((citation) => <details key={citation.chunk_id}>
            <summary>[{citation.id}] {citation.title}{citation.changed ? ' (note changed since review)' : ''}</summary>
            <p>{citation.path}</p><blockquote>{citation.evidence}</blockquote>
          </details>)}
        </> : <p>{{
          restricted: 'Access to this review has changed.',
          running: 'Review in progress. Reopen this page to refresh its status.',
          interrupted: 'Review interrupted by a restart.',
          failed: 'Review failed.',
        }[item.status]}</p>}
        {['interrupted', 'failed'].includes(item.status) && <button type="button" className="agent-button-secondary"
          disabled={sending} onClick={() => { setQuestion(item.question); setSelected(item.source_ids); }}>Use question again</button>}
      </article>)}
      {loading && <p role="status">Loading indexed notes…</p>}
      {sending && <p role="status">Reviewing selected notes…</p>}
      {error && <p role="alert">{error}</p>}
      <form onSubmit={submit}>
        <fieldset className="agent-tool-fieldset" disabled={sending || loading}>
          <legend>Notes for this question</legend>
          {!loading && !notes.length && <p>Scan notes in Brain and grant Brain access in the agent profile.</p>}
          {notes.map((note) => <label className="agent-tool-option" key={note.id}>
            <input type="checkbox" checked={selected.includes(note.id)} onChange={(e) => {
              setSelected(e.target.checked ? [...selected, note.id] : selected.filter((id) => id !== note.id));
            }} /> {note.path}
          </label>)}
        </fieldset>
        <label className="agent-field">Task<textarea value={question} onChange={(e) => setQuestion(e.target.value)}
          disabled={sending} rows={3} maxLength={2000} placeholder="What is still open on this project?" /></label>
        <button type="submit" className="agent-button-primary" disabled={loading || sending || !selected.length || question.trim().length < 3}>Send task</button>
      </form>
    </section>
  </div></div>;
}

export default function AgentAssignments({ onBack }) {
  const { agentId } = useParams();
  const { agents } = useAgents();
  return <AssignmentThread key={agentId} agentId={agentId}
    agentName={agents.find((agent) => agent.id === agentId)?.display_name || agentId} onBack={onBack} />;
}
