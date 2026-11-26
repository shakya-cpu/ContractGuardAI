import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, useLocation } from 'react-router-dom';
import ContractWorkspace from './ContractWorkspace';

function CurrentLocation() {
  const location = useLocation();
  return <output data-testid="current-location">{location.pathname}{location.search}</output>;
}

describe('ContractWorkspace', () => {
  beforeEach(() => {
    sessionStorage.setItem('contractguard_access_token', 'test-token');
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => ({
      ok: true,
      json: async () => String(input).endsWith('/contracts') ? [] : [],
    })));
  });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });

  it('shows the contract upload flow and empty state', async () => {
    render(<MemoryRouter><ContractWorkspace /></MemoryRouter>);
    expect(await screen.findByRole('heading', { name: 'No contracts uploaded' })).toBeInTheDocument();
    expect(screen.getByLabelText('Contract document')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /upload contract/i })).toBeDisabled();
  });

  it('creates a pinned review and displays structured findings with evidence', async () => {
    let reviewCreated = false;
    const evaluationControl: { finish?: () => void } = {};
    const contract = { id: 5, name: 'Vendor MSA', original_filename: 'vendor.txt', file_type: 'txt', byte_size: 120, checksum: 'abc', status: 'ready', error_message: null, clause_count: 1, review_count: 1, created_at: '2026-01-01T00:00:00Z' };
    const playbooks = [{ id: 2, name: 'Standard Terms', description: '', created_at: '2026-01-01T00:00:00Z', versions: [{ id: 9, version_number: 1, original_filename: 'terms.md', file_type: 'md', byte_size: 100, checksum: 'def', status: 'active', extraction_status: 'completed', error_message: null, extracted_page_count: 0, embedding_provider: 'development-hash-v1', created_at: '2026-01-01T00:00:00Z' }] }];
    const review = { id: 7, contract_id: 5, playbook_version_id: 9, status: 'queued', error_message: null, created_at: '2026-01-01T00:00:00Z' };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/contracts') && !init?.method) return { ok: true, json: async () => [contract] } as unknown as Response;
      if (url.endsWith('/playbooks')) return { ok: true, json: async () => playbooks } as unknown as Response;
      if (url.endsWith('/contracts/5/reviews') && init?.method === 'POST') { reviewCreated = true; return { ok: true, json: async () => review } as unknown as Response; }
      if (url.endsWith('/contracts/5/reviews')) return { ok: true, json: async () => reviewCreated ? [review] : [] } as unknown as Response;
      if (url.endsWith('/reviews/7/evaluate')) return new Promise<Response>((resolve) => { evaluationControl.finish = () => resolve({ ok: true, json: async () => ({ ...review, status: 'ready' }) } as unknown as Response); });
      if (url.endsWith('/reviews/7/findings')) return { ok: true, json: async () => [{ id: 4, review_id: 7, contract_clause_id: 12, risk_level: 'UNASSESSED', issue: 'Evaluation is not configured.', exposure: 'No legal conclusion was generated.', policy_position: 'One passage retrieved.', recommended_action: 'Review manually.', confidence: 0, status: 'open', evaluation_provider: 'development-unassessed-v1', prompt_version: 'contract-review-v1', schema_version: 'finding-v1', evidence: [{ id: 3, policy_chunk_id: 8, rank: 1, similarity: 0.23, quoted_text: 'Cap liability at fees paid.', source_page: 2, source_section: 'Liability' }] }] } as unknown as Response;
      return { ok: true, json: async () => [] } as unknown as Response;
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<MemoryRouter><CurrentLocation /><ContractWorkspace /></MemoryRouter>);

    fireEvent.click(await screen.findByRole('button', { name: 'Start review' }));
    fireEvent.click(await screen.findByRole('button', { name: 'View review 7 details' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Run evaluation' }));

    expect(await screen.findByText('Evaluation in progress')).toBeInTheDocument();
    expect(screen.getByText(/please keep this page open/i)).toBeInTheDocument();
    evaluationControl.finish?.();
    expect(await screen.findByText(/Difference 1 · UNASSESSED/)).toBeInTheDocument();
    expect(screen.getByRole('complementary', { name: 'Actions for difference 1' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Take action' })).toBeInTheDocument();
    expect(screen.getByText(/Cap liability at fees paid/)).toBeInTheDocument();
    expect(screen.getByText(/development-unassessed-v1/)).toBeInTheDocument();
    const reviewToggle = screen.getByRole('button', { name: 'Hide review 7 details' });
    fireEvent.click(reviewToggle);
    expect(screen.queryByText(/Cap liability at fees paid/)).not.toBeInTheDocument();
    expect(screen.getByTestId('current-location')).toHaveTextContent('/');
    fireEvent.click(screen.getByRole('button', { name: 'View review 7 details' }));
    expect(await screen.findByText(/Cap liability at fees paid/)).toBeInTheDocument();
    expect(screen.getByTestId('current-location')).toHaveTextContent('/');
  });
});
