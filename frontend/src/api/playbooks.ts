import { AuthUser } from './auth';

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000/api/v1';
const token = () => sessionStorage.getItem('contractguard_access_token');

export type PlaybookVersion = {
  id: number;
  version_number: number;
  original_filename: string;
  file_type: string;
  byte_size: number;
  checksum: string;
  status: 'draft' | 'active' | 'inactive' | 'failed';
  extraction_status: string;
  error_message: string | null;
  extracted_page_count: number;
  embedding_provider: string | null;
  created_at: string;
};

export type Playbook = {
  id: number;
  name: string;
  description: string;
  created_at: string;
  versions: PlaybookVersion[];
};

export type PolicyRule = { id: number; section: string; title: string; rule_text: string; position: number; source_page: number | null };

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: { Authorization: `Bearer ${token()}`, ...(init.headers ?? {}) },
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = body.error?.message ?? body.detail ?? message;
    } catch { /* use status message */ }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const listPlaybooks = () => request<Playbook[]>('/playbooks');
export const createPlaybook = (name: string, description: string) =>
  request<Playbook>('/playbooks', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, description }) });
export const uploadPlaybookVersion = (id: number, file: File) => {
  const form = new FormData();
  form.append('file', file);
  return request<PlaybookVersion>(`/playbooks/${id}/versions`, { method: 'POST', body: form });
};
export const setVersionActive = (playbookId: number, versionId: number, active: boolean) =>
  request<PlaybookVersion>(`/playbooks/${playbookId}/versions/${versionId}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' });
export const extractPlaybookVersion = (playbookId: number, versionId: number) =>
  request<{ extraction_status: string; page_count: number; rule_count: number; chunk_count: number; error_message: string | null }>(`/playbooks/${playbookId}/versions/${versionId}/extract`, { method: 'POST' });
export const listPlaybookRules = (playbookId: number, versionId: number) =>
  request<PolicyRule[]>(`/playbooks/${playbookId}/versions/${versionId}/rules`);
export const deletePlaybook = (id: number) => request<void>(`/playbooks/${id}`, { method: 'DELETE' });

export async function downloadPlaybookVersion(playbookId: number, version: PlaybookVersion): Promise<void> {
  const response = await fetch(`${apiBaseUrl}/playbooks/${playbookId}/versions/${version.id}/file`, {
    headers: { Authorization: `Bearer ${token()}` },
  });
  if (!response.ok) throw new Error(`Download failed (${response.status})`);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = version.original_filename;
  link.click();
  URL.revokeObjectURL(url);
}

export function canManagePlaybooks(user: AuthUser): boolean { return user.role === 'ADMIN'; }
