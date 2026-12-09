import React from 'react';
import { MemoryRouter, useNavigate } from 'react-router-dom';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import App from '../App';

function BrowserBack() {
  const navigate = useNavigate();
  return <button onClick={() => navigate(-1)}>Browser back</button>;
}

afterEach(() => vi.unstubAllGlobals());

it('opens Agents directly and restores it after navigating to Chat and going back', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Offline')));
  render(<MemoryRouter initialEntries={['/agents']}><App /><BrowserBack /></MemoryRouter>);
  const nav = within(screen.getByRole('navigation', { name: 'Workspace navigation' }));
  expect(await screen.findByRole('heading', { name: 'Agents' })).toBeVisible();
  expect(nav.getByRole('button', { name: 'Agents' })).toHaveAttribute('aria-current', 'page');
  fireEvent.click(nav.getByRole('button', { name: 'Chat' }));
  const composer = screen.getByRole('combobox', { name: 'Message input' });
  fireEvent.click(screen.getByRole('button', { name: /Draft a release note/ }));
  expect(composer).toHaveFocus();
  expect(composer.value).toContain('Draft a release note');
  fireEvent.change(composer, { target: { value: 'My own draft' } });
  expect(screen.getByRole('button', { name: /Summarize notes/ })).toBeDisabled();
  fireEvent.click(screen.getByRole('button', { name: 'Browser back' }));
  expect(await screen.findByRole('heading', { name: 'Agents' })).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Use dark theme' }));
  expect(document.documentElement).toHaveAttribute('data-theme', 'dark');
  fireEvent.click(screen.getByRole('button', { name: 'Inspector', exact: true }));
  const inspector = within(screen.getByRole('complementary', { name: 'Inspector' }));
  fireEvent.click(inspector.getByRole('button', { name: 'Telemetry' }));
  expect(inspector.getByRole('heading', { name: 'Connection' })).toBeVisible();
  fireEvent.click(screen.getByRole('button', { name: 'Use light theme' }));
  expect(document.documentElement).toHaveAttribute('data-theme', 'light');
});
