import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Contract } from '../../api/contracts';
import ContractDecision from './ContractDecision';

const contract = {
  id: 5, name: 'Vendor MSA', original_filename: 'vendor.pdf', file_type: 'pdf', byte_size: 1, checksum: 'abc',
  status: 'ready', error_message: null, clause_count: 1, review_count: 1, decision_status: null,
  decision_note: null, decided_by: null, decided_at: null, created_at: '2026-01-01T00:00:00Z',
} as Contract;

describe('ContractDecision', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });

  it('saves a final outcome and its rationale', async () => {
    sessionStorage.setItem('contractguard_access_token', 'test-token');
    const updated = { ...contract, decision_status: 'approved', decision_note: 'All findings addressed.', decided_by: 3, decided_at: '2026-01-01T00:00:00Z' };
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => ({ ok: true, json: async () => {
      expect(JSON.parse(String(init?.body))).toEqual({ decision: 'approved', note: 'All findings addressed.' });
      return updated;
    } }) as Response);
    vi.stubGlobal('fetch', fetchMock);
    const onUpdated = vi.fn();
    render(<ContractDecision contract={contract} onUpdated={onUpdated} />);

    fireEvent.change(screen.getByLabelText('Outcome'), { target: { value: 'approved' } });
    fireEvent.change(screen.getByLabelText(/Decision note/), { target: { value: 'All findings addressed.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save final decision' }));

    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith(updated));
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/contracts/5/decision'), expect.objectContaining({ method: 'PATCH' }));
  });

  it('locks an approved contract outcome against editing', () => {
    render(<ContractDecision contract={{ ...contract, decision_status: 'approved', decision_note: 'Signed off.' }} onUpdated={vi.fn()} />);
    expect(screen.getByText('Final approval is locked')).toBeInTheDocument();
    expect(screen.getByText(/can no longer be changed/i)).toBeInTheDocument();
    expect(screen.queryByLabelText('Outcome')).not.toBeInTheDocument();
  });
});
