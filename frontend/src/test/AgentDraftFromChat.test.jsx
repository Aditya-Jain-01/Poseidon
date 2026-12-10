import React from 'react';
import { expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AgentContext } from '../context/AgentContext';
import ChatAgentDraft from '../components/ChatDock/ChatAgentDraft';
import * as api from '../api/agents';

it('keeps the description for retry, hands focus to the editor, and saves only on request', async () => {
  HTMLDialogElement.prototype.showModal ||= function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close ||= function () { this.removeAttribute('open'); };
  const generated = { draft: { display_name: 'Study Coach', personality: 'Coach the learner.' },
    suggested_capabilities: ['invented_connector'] };
  vi.spyOn(api, 'draftAgent').mockRejectedValueOnce(new Error('Provider unavailable')).mockResolvedValue(generated);
  vi.spyOn(api, 'fetchToolCatalog').mockResolvedValue([]);
  const createAgent = vi.fn().mockResolvedValue({ id: 'study-coach' });
  render(<AgentContext.Provider value={{ createAgent, setActiveAgentId: vi.fn() }}><ChatAgentDraft /></AgentContext.Provider>);
  const trigger = screen.getByRole('button', { name: 'Draft agent' });
  fireEvent.click(trigger);
  const description = screen.getByLabelText('What should the agent do?');
  fireEvent.change(description, { target: { value: 'Help me study' } });
  fireEvent.click(screen.getByRole('button', { name: 'Generate draft' }));
  await screen.findByRole('alert');
  expect(description).toHaveValue('Help me study');
  fireEvent.click(screen.getByRole('button', { name: 'Generate draft' }));
  const name = await screen.findByLabelText('Name');
  expect(name).toHaveFocus();
  expect(screen.getByText(/invented_connector \(unavailable\)/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Close editor' }));
  expect(createAgent).not.toHaveBeenCalled();
  expect(trigger).toHaveFocus();
  fireEvent.click(trigger);
  fireEvent.click(screen.getByRole('button', { name: 'Generate draft' }));
  fireEvent.change(await screen.findByLabelText('Name'), { target: { value: 'My Study Coach' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save draft' }));
  await waitFor(() => expect(createAgent).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
    display_name: 'My Study Coach', enabled: false, delegatable: false, tools: [],
  })));
});
