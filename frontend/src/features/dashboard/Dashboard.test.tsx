import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import Dashboard from './Dashboard';

describe('Dashboard', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });

  it('shows only the approved, active-playbook, and in-progress review panels', async () => {
    sessionStorage.setItem('contractguard_access_token', 'test-token');
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/contracts')) return { ok: true, json: async () => [
        { id: 1, name: 'Approved MSA', assigned_to: 'admin@example.com', contract_duration: '18 months', status: 'completed', decision_status: 'approved' },
        { id: 2, name: 'Draft NDA', assigned_to: null, contract_duration: null, status: 'ready', decision_status: null },
      ] } as Response;
      if (url.endsWith('/playbooks')) return { ok: true, json: async () => [{
        id: 9, name: 'Company Playbook', description: '', created_at: '2026-01-01T00:00:00Z',
        versions: [{ id: 12, version_number: 3, original_filename: 'policy.md', file_type: 'md', byte_size: 1, checksum: 'abc', status: 'active', extraction_status: 'completed', error_message: null, extracted_page_count: 0, embedding_provider: 'openai', created_at: '2026-01-01T00:00:00Z' }],
      }] } as Response;
      if (url.endsWith('/reviews')) return { ok: true, json: async () => [
        { id: 1, contract_id: 1, playbook_version_id: 12, status: 'queued', error_message: null, created_at: '2026-01-01T00:00:00Z' },
        { id: 2, contract_id: 2, playbook_version_id: 12, status: 'evaluating', error_message: null, created_at: '2026-01-01T00:00:00Z' },
        { id: 3, contract_id: 2, playbook_version_id: 12, status: 'ready', error_message: null, created_at: '2026-01-01T00:00:00Z' },
      ] } as Response;
      return { ok: false } as Response;
    }));

    render(<Dashboard />);

    expect(await screen.findByText('Company Playbook')).toBeInTheDocument();
    expect(screen.getByText('Approved contracts')).toBeInTheDocument();
    expect(screen.getByText('Contract reviews in progress')).toBeInTheDocument();
    expect(screen.getByText('Version 3')).toBeInTheDocument();
    expect(screen.getByText('#CT001')).toBeInTheDocument();
    expect(screen.getByText('Approved MSA')).toBeInTheDocument();
    expect(screen.getByText('admin@example.com')).toBeInTheDocument();
    expect(screen.getByText('18 months')).toBeInTheDocument();
    expect(screen.getByText('Current date & time')).toBeInTheDocument();
    expect(screen.getByText('2', { selector: 'strong' })).toBeInTheDocument();
    expect(screen.getAllByRole('article')).toHaveLength(3);
  });
});
