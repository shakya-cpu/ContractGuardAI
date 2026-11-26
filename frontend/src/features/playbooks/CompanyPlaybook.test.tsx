import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import CompanyPlaybook from './CompanyPlaybook';

const reviewer = { id: 2, email: 'reviewer@example.com', role: 'REVIEWER' as const, is_active: true, created_at: '2026-01-01T00:00:00Z' };
const admin = { ...reviewer, id: 1, email: 'admin@example.com', role: 'ADMIN' as const };

describe('CompanyPlaybook', () => {
  beforeEach(() => {
    sessionStorage.setItem('contractguard_access_token', 'test-token');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => [] }));
  });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });

  it('lets administrators create playbooks', async () => {
    render(<MemoryRouter><CompanyPlaybook user={admin} /></MemoryRouter>);
    expect(await screen.findByRole('heading', { name: 'Add a playbook' })).toBeInTheDocument();
    expect(screen.getByLabelText('Playbook name')).toBeInTheDocument();
  });

  it('keeps playbook mutations out of the reviewer UI', async () => {
    render(<MemoryRouter><CompanyPlaybook user={reviewer} /></MemoryRouter>);
    expect(await screen.findByRole('heading', { name: 'No playbooks added' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Add a playbook' })).not.toBeInTheDocument();
  });
});
