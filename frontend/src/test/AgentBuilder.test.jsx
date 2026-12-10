import React from 'react';
import { expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AgentContext } from '../context/AgentContext';
import { MemoryRouter } from 'react-router-dom';
import SettingsDialog from '../pages/Settings/SettingsDialog';
import AgentEditor from '../components/AgentView/AgentEditor';
import * as api from '../api/agents';

vi.mock('../pages/Settings/Settings', () => ({ default: () => null }));

it('previews, enables, delegates, and preserves edits on a stale save', async () => {
  const draft = { id: 'coach', display_name: 'Study Coach', personality: 'Help me study.',
    model_preset: 'local', enabled: false, revision: 'first' };
  const enabled = { ...draft, enabled: true, revision: 'second' };
  vi.spyOn(api, 'fetchToolCatalog').mockResolvedValue([]);
  vi.spyOn(api, 'previewAgent').mockResolvedValue({ answer: 'Try retrieval practice.' });
  vi.spyOn(api, 'fetchAgent').mockResolvedValue({ ...enabled, display_name: 'Latest Coach' });
  const updateAgent = vi.fn().mockResolvedValueOnce(enabled)
    .mockResolvedValueOnce({ ...enabled, delegatable: true, revision: 'third' })
    .mockRejectedValueOnce(Object.assign(new Error('Agent has changed. Reload.'), { status: 409 }));
  render(<AgentContext.Provider value={{ updateAgent }}><AgentEditor agent={draft} onClose={vi.fn()} /></AgentContext.Provider>);
  const name = screen.getByLabelText('Name');
  expect(name).toHaveFocus();
  fireEvent.change(screen.getByLabelText('Preview question'), { target: { value: 'How should I study?' } });
  fireEvent.click(screen.getByRole('button', { name: 'Preview' }));
  await screen.findByText('Try retrieval practice.');
  fireEvent.click(screen.getByRole('button', { name: 'Enable' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Allow delegation' }));
  await screen.findByRole('button', { name: 'Turn off delegation' });
  expect(updateAgent).toHaveBeenNthCalledWith(2, 'coach', expect.objectContaining({ revision: 'second', delegatable: true }));
  fireEvent.change(name, { target: { value: 'My edits' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Load latest revision' }));
  expect(name).toHaveValue('My edits');
  await waitFor(() => expect(name).toHaveValue('Latest Coach'));
});


it('opens the same shared editor from Settings and restores focus on cancel', async () => {
  HTMLDialogElement.prototype.showModal ||= function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close ||= function () { this.removeAttribute('open'); };
  vi.spyOn(api, 'fetchToolCatalog').mockResolvedValue([]);
  const createAgent = vi.fn();
  render(<MemoryRouter><AgentContext.Provider value={{ createAgent }}>
    <SettingsDialog />
  </AgentContext.Provider></MemoryRouter>);
  const trigger = screen.getByRole('button', { name: 'Create agent' });
  trigger.focus();
  fireEvent.click(trigger);
  expect(await screen.findByLabelText('Name')).toHaveFocus();
  fireEvent.click(screen.getByRole('button', { name: 'Close editor' }));
  expect(trigger).toHaveFocus();
  expect(createAgent).not.toHaveBeenCalled();
});
