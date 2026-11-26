import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Finding } from '../../api/contracts';
import FindingDecision from './FindingDecision';

const finding = {
  id: 4, review_id: 7, contract_clause_id: 12, risk_level: 'MEDIUM', issue: 'Potential issue', exposure: 'Exposure',
  policy_position: 'Playbook position', recommended_action: 'Review this clause', confidence: 0.8, status: 'open',
  reviewer_note: null, edited_recommendation: null, reviewed_by: null, reviewed_at: null,
  evaluation_provider: 'test', prompt_version: 'v1', schema_version: 'v1', evidence: [],
} as Finding;

describe('FindingDecision', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });

  it('persists a reviewer decision and note', async () => {
    sessionStorage.setItem('contractguard_access_token', 'test-token');
    const updated = { ...finding, status: 'accepted', reviewer_note: 'Approved after review.', reviewed_by: 3, reviewed_at: '2026-01-01T00:00:00Z' };
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => ({ ok: true, json: async () => {
      expect(JSON.parse(String(init?.body))).toEqual({ decision: 'accepted', note: 'Approved after review.' });
      return updated;
    } }) as Response);
    vi.stubGlobal('fetch', fetchMock);
    const onUpdated = vi.fn();
    render(<FindingDecision finding={finding} onUpdated={onUpdated} />);

    fireEvent.change(screen.getByLabelText('Decision'), { target: { value: 'accepted' } });
    fireEvent.change(screen.getByLabelText(/Reviewer note/), { target: { value: 'Approved after review.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save decision' }));

    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith(updated));
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/findings/4/decision'), expect.objectContaining({ method: 'PATCH' }));
  });

  it('requires a revised recommendation for an edit', () => {
    render(<FindingDecision finding={finding} onUpdated={vi.fn()} />);
    fireEvent.change(screen.getByLabelText('Decision'), { target: { value: 'edited' } });
    expect(screen.getByLabelText('Revised recommendation')).toBeRequired();
    expect(screen.getByRole('button', { name: 'Save decision' })).toBeDisabled();
  });

  it('hides editable controls after contract approval', () => {
    render(<FindingDecision finding={{ ...finding, status: 'accepted', reviewer_note: 'Resolved.' }} locked onUpdated={vi.fn()} />);
    expect(screen.getByText('Reviewer decision locked')).toBeInTheDocument();
    expect(screen.getByText('Resolved.')).toBeInTheDocument();
    expect(screen.queryByLabelText('Decision')).not.toBeInTheDocument();
  });
});
