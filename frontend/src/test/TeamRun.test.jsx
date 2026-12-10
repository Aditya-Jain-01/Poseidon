import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import * as api from '../api/chat';
import { AgentContext } from '../context/AgentContext';
import { HealthContext } from '../context/HealthContext';
import { ChatProvider, useChat } from '../context/ChatContext';
import ChatDock from '../components/ChatDock/ChatDock';
import RightPanel from '../components/RightPanel/RightPanel';

function Workbench() {
  const { isOverviewOpen, closeOverview } = useChat();
  return <><ChatDock /><RightPanel isCollapsed={!isOverviewOpen} onToggleCollapse={closeOverview} /></>;
}

function openChat() {
  return render(<MemoryRouter>
    <AgentContext.Provider value={{ activeAgentId: 'poseidon', agents: [] }}>
      <HealthContext.Provider value={{ capabilities: { team_enabled: true }, isConnected: true }}>
        <ChatProvider><Workbench /></ChatProvider>
      </HealthContext.Provider>
    </AgentContext.Provider>
  </MemoryRouter>);
}

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

it('starts a durable team run, restores its inspector, and observes a confirmed stop', async () => {
  const start = vi.spyOn(api, 'startTeamRun').mockResolvedValue({ run_id: 'atlas-run', status: 'queued' });
  const base = { run_id: 'atlas-run', reply: null, error: null, children: [], receipts: [] };
  let status = 'running';
  vi.spyOn(api, 'getTeamRun').mockImplementation(async () => ({ ...base, status }));
  const stop = vi.spyOn(api, 'cancelTeamRun').mockImplementation(async () => {
    status = 'cancel_requested';
    return { ...base, status };
  });

  const first = openChat();
  fireEvent.click(screen.getByRole('button', { name: 'Team', exact: true }));
  fireEvent.change(screen.getByRole('combobox'), { target: { value: 'Review Atlas' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }));
  await screen.findByText('running');
  expect(start).toHaveBeenCalledTimes(1);
  first.unmount();

  openChat();
  const trigger = await screen.findByRole('button', { name: 'View activity' });
  fireEvent.click(trigger);
  const activity = screen.getByRole('region', { name: 'Team activity' });
  await waitFor(() => expect(within(activity).getByRole('status')).toHaveTextContent('running'));
  const close = screen.getByTitle('Close Inspector');
  expect(close).toHaveFocus();
  fireEvent.keyDown(close, { key: 'Escape' });
  expect(trigger).toHaveFocus();
  fireEvent.click(trigger);
  fireEvent.click(within(screen.getByRole('region', { name: 'Team activity' })).getByRole('button', { name: 'Stop run' }));
  expect(stop).toHaveBeenCalledWith('atlas-run');
  await waitFor(() => expect(screen.getByRole('button', { name: 'Stop run' })).toBeDisabled());
  status = 'cancelled';
  await waitFor(() => expect(within(screen.getByRole('region', { name: 'Team activity' }))
    .getByRole('status')).toHaveTextContent('cancelled'), { timeout: 2000 });
  expect(start).toHaveBeenCalledTimes(1);
});
