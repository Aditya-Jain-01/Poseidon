import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { AgentContext } from '../context/AgentContext';
import * as agentsApi from '../api/agents';
import AgentView from '../components/AgentView/AgentView';

describe('AgentView', () => {
  it('creates a custom profile with only an available tool from the catalog', async () => {
    vi.spyOn(agentsApi, 'fetchToolCatalog').mockResolvedValue([
      { id: 'calendar_read', label: 'Read local calendar', description: 'Read events', access: 'read', available: true },
      { id: 'slack_messages', label: 'Slack', description: 'Not installed', access: 'write', available: false },
    ]);
    const createAgent = vi.fn().mockResolvedValue({ id: 'study_coach' });
    const context = {
      agents: [{ id: 'poseidon', display_name: 'Poseidon', role: 'Assistant', tools: [], is_prebuilt: true }],
      activeAgent: { id: 'poseidon', display_name: 'Poseidon', role: 'Assistant', tools: [], is_prebuilt: true },
      setActiveAgentId: vi.fn(), healthStatus: {}, llmSettings: {}, checkAgentHealth: vi.fn(),
      testAllConnections: vi.fn(), createAgent, updateAgent: vi.fn(),
      isLoading: false, error: null,
    };
    render(<AgentContext.Provider value={context}><AgentView /></AgentContext.Provider>);

    expect(screen.queryByRole('button', { name: 'Edit profile' })).not.toBeInTheDocument();
    const profile = screen.getByRole('button', { name: 'Details for Poseidon' });
    fireEvent.click(profile);
    expect(screen.getByRole('button', { name: 'Edit profile' })).toBeVisible();
    fireEvent.click(profile);
    expect(screen.queryByRole('button', { name: 'Edit profile' })).not.toBeInTheDocument();
    context.setActiveAgentId.mockClear();

    fireEvent.click(screen.getByRole('button', { name: 'New agent' }));
    await screen.findByText('Read local calendar');
    expect(screen.getByRole('checkbox', { name: /Slack/ })).toBeDisabled();
    fireEvent.change(screen.getByPlaceholderText('Study Coach'), { target: { value: 'Study Coach' } });
    fireEvent.change(screen.getByPlaceholderText('Describe its role, working style, and limits.'), { target: { value: 'Help me plan study sessions.' } });
    fireEvent.click(screen.getByRole('checkbox', { name: /Read local calendar/ }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Create agent' }));

    await waitFor(() => expect(createAgent).toHaveBeenCalledWith(expect.objectContaining({
      display_name: 'Study Coach', model_preset: 'local', tools: ['calendar_read'],
    })));
    expect(context.setActiveAgentId).toHaveBeenCalledWith('study_coach');
  });
});
