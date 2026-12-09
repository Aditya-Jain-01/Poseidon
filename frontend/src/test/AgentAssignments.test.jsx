import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import AgentAssignments from '../components/AgentView/AgentAssignments';
import { AgentContext } from '../context/AgentContext';
import { api } from '../api/client';

vi.mock('../api/client', () => ({ api: vi.fn() }));

test('sends selected notes to the agent bound to the page', async () => {
  api.mockImplementation(async (path, options) => {
    if (path.endsWith('/sources')) return [{ id: 'atlas', path: 'raw/atlas.md' }, { id: 'other', path: 'raw/other.md' }];
    if (options?.method !== 'POST') return [];
    expect(path).toBe('/agents/reviewer/assignments');
    expect(options.body.source_ids).toEqual(['atlas']);
    return { ...options.body, status: 'completed', result: { answer: 'Atlas needs a review.', sources: [] } };
  });
  render(<MemoryRouter initialEntries={['/agent-tasks/reviewer']}>
    <Routes><Route path="/agent-tasks/:agentId" element={
      <AgentContext.Provider value={{ agents: [{ id: 'reviewer', display_name: 'Reviewer' }], activeAgentId: 'poseidon' }}>
        <AgentAssignments onBack={() => {}} />
      </AgentContext.Provider>
    } /></Routes>
  </MemoryRouter>);

  fireEvent.click(await screen.findByLabelText('raw/atlas.md'));
  fireEvent.change(screen.getByLabelText('Task'), { target: { value: 'What is left on Atlas?' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send task' }));
  expect(await screen.findByText('Atlas needs a review.')).toBeInTheDocument();
});
