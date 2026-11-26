import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import ReviewHistory from './ReviewHistory';

function mockHistoryFetch() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith('/reviews/7') && init?.method === 'DELETE') return { ok: true, status: 204 } as Response;
    if (url.endsWith('/reviews')) return { ok: true, json: async () => [{ id: 7, contract_id: 3, playbook_version_id: 2, status: 'ready', error_message: null, created_at: '2026-01-01T00:00:00Z' }] } as Response;
    if (url.endsWith('/contracts')) return { ok: true, json: async () => [{ id: 3, name: 'Vendor MSA', original_filename: 'vendor.pdf' }] } as Response;
    return { ok: true, json: async () => [] } as Response;
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

describe('ReviewHistory', () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('lists reviews and exposes deletion only to administrators', async () => {
    mockHistoryFetch();
    render(<MemoryRouter><ReviewHistory isAdmin={false} /></MemoryRouter>);
    expect(await screen.findByText('Vendor MSA')).toBeInTheDocument();
    expect(screen.getByText('Playbook version 2')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete review' })).not.toBeInTheDocument();
  });

  it('deletes a review after administrator confirmation', async () => {
    const fetchMock = mockHistoryFetch();
    vi.stubGlobal('confirm', vi.fn(() => true));
    render(<MemoryRouter><ReviewHistory isAdmin /></MemoryRouter>);
    expect(await screen.findByText('Vendor MSA')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Delete review' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/reviews/7'), expect.objectContaining({ method: 'DELETE' })));
    expect(await screen.findByRole('heading', { name: 'No reviews yet' })).toBeInTheDocument();
  });

  it('opens the review selected in the URL and loads its findings', async () => {
    const fetchMock = mockHistoryFetch();
    render(<MemoryRouter initialEntries={['/history?reviewId=7']}><ReviewHistory isAdmin={false} /></MemoryRouter>);
    expect(await screen.findByText('No findings have been generated for this review yet.')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/reviews/7/findings'), expect.anything());
  });
});
