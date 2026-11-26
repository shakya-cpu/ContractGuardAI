import { Playbook, PlaybookVersion } from './playbooks';

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000/api/v1';
const authHeaders = () => ({ Authorization: `Bearer ${sessionStorage.getItem('contractguard_access_token')}` });

export type Contract = {
  id: number;
  name: string;
  original_filename: string;
  file_type: string;
  byte_size: number;
  checksum: string;
  status: 'uploaded' | 'processing' | 'ready' | 'failed' | 'completed';
  error_message: string | null;
  assigned_to: string | null;
  contract_duration: string | null;
  clause_count: number;
  review_count: number;
  decision_status: 'approved' | 'approved_with_changes' | 'rejected' | 'escalated' | null;
  decision_note: string | null;
  decided_by: number | null;
  decided_at: string | null;
  created_at: string;
};
export type ContractClause = { id: number; clause_type: string; title: string; text: string; sequence: number; source_page: number | null; classification_confidence: number };
export type Review = { id: number; contract_id: number; playbook_version_id: number; status: 'queued' | 'evaluating' | 'ready' | 'failed'; error_message: string | null; created_at: string };
export type RetrievedEvidence = { id: number; policy_chunk_id: number; rank: number; similarity: number; quoted_text: string; source_page: number | null; source_section: string };
export type Finding = { id: number; review_id: number; contract_clause_id: number; risk_level: string; issue: string; exposure: string; policy_position: string; recommended_action: string; confidence: number; status: string; reviewer_note: string | null; edited_recommendation: string | null; reviewed_by: number | null; reviewed_at: string | null; evaluation_provider: string; prompt_version: string; schema_version: string; evidence: RetrievedEvidence[] };
export type ActivePlaybook = { playbook: Playbook; version: PlaybookVersion };

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers: { ...authHeaders(), ...(init.headers ?? {}) } });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try { const body = await response.json(); message = body.error?.message ?? body.detail ?? message; } catch { /* use status message */ }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const listContracts = () => request<Contract[]>('/contracts');
export const listReviews = () => request<Review[]>('/reviews');
export const listActivePlaybooks = async (): Promise<ActivePlaybook[]> => {
  const playbooks = await request<Playbook[]>('/playbooks');
  return playbooks.flatMap((playbook) => playbook.versions.filter((version) => version.status === 'active' && version.extraction_status === 'completed').map((version) => ({ playbook, version })));
};
export const uploadContract = (file: File, name: string) => {
  const form = new FormData(); form.append('file', file); if (name.trim()) form.append('name', name.trim());
  return request<Contract>('/contracts', { method: 'POST', body: form });
};
export const processContract = (id: number) => request<Contract>(`/contracts/${id}/process`, { method: 'POST' });
export const getContractClauses = (id: number) => request<ContractClause[]>(`/contracts/${id}/clauses`);
export const listContractReviews = (id: number) => request<Review[]>(`/contracts/${id}/reviews`);
export const createReview = (contractId: number, playbookVersionId: number) => request<Review>(`/contracts/${contractId}/reviews`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ playbook_version_id: playbookVersionId }) });
export const evaluateReview = (reviewId: number) => request<Review>(`/reviews/${reviewId}/evaluate`, { method: 'POST' });
export const listReviewFindings = (reviewId: number) => request<Finding[]>(`/reviews/${reviewId}/findings`);
export const updateFindingDecision = (findingId: number, payload: { decision: 'accepted' | 'rejected' | 'edited' | 'legal_review'; note: string; edited_recommendation?: string }) => request<Finding>(`/findings/${findingId}/decision`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
export const deleteReview = (reviewId: number) => request<void>(`/reviews/${reviewId}`, { method: 'DELETE' });
export const deleteContract = (id: number) => request<void>(`/contracts/${id}`, { method: 'DELETE' });
export const decideContract = (id: number, payload: { decision: 'approved' | 'approved_with_changes' | 'rejected' | 'escalated'; note: string }) => request<Contract>(`/contracts/${id}/decision`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });

export async function downloadContract(contract: Contract): Promise<void> {
  const response = await fetch(`${apiBaseUrl}/contracts/${contract.id}/file`, { headers: authHeaders() });
  if (!response.ok) throw new Error(`Download failed (${response.status})`);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a'); link.href = url; link.download = contract.original_filename; link.click(); URL.revokeObjectURL(url);
}
