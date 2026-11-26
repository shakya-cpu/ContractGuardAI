import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';

describe('authenticated workspace shell', () => {
  beforeEach(() => sessionStorage.clear());
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('requires sign-in before showing workspace content', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true }));
    render(<MemoryRouter><App /></MemoryRouter>);
    expect(await screen.findByRole('heading', { name: /welcome back/i })).toBeInTheDocument();
    expect(screen.getByLabelText('Work email')).toBeInTheDocument();
    expect(screen.queryByText('Company Playbook')).not.toBeInTheDocument();
  });

  it('shows the signed-in user and human-review notice', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/auth/login')) return { ok: true, json: async () => ({ access_token: 'test-token' }) } as unknown as Response;
      if (url.endsWith('/auth/me')) return { ok: true, json: async () => ({ id: 1, email: 'reviewer@example.com', role: 'REVIEWER', is_active: true, created_at: '2026-01-01T00:00:00Z' }) } as unknown as Response;
      return { ok: true } as unknown as Response;
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<MemoryRouter><App /></MemoryRouter>);
    fireEvent.change(await screen.findByLabelText('Work email'), { target: { value: 'reviewer@example.com' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'example-password' } });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    expect(await screen.findByText('Company Playbook')).toBeInTheDocument();
    expect(screen.getByText('reviewer@example.com')).toBeInTheDocument();
    expect(screen.getByText(/AI recommendations are advisory/i)).toBeInTheDocument();
    const themeToggle = screen.getByRole('button', { name: 'Switch to dark theme' });
    fireEvent.click(themeToggle);
    expect(document.documentElement.dataset.theme).toBe('dark');
    fireEvent.click(screen.getByRole('button', { name: 'Switch to light theme' }));
    expect(document.documentElement.dataset.theme).toBe('light');
    await waitFor(() => expect(sessionStorage.getItem('contractguard_access_token')).toBe('test-token'));
  });
});
