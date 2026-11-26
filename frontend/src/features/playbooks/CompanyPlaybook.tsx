import { FormEvent, useCallback, useEffect, useState } from 'react';
import { AuthUser } from '../../api/auth';
import { canManagePlaybooks, createPlaybook, deletePlaybook, downloadPlaybookVersion, extractPlaybookVersion, listPlaybookRules, listPlaybooks, Playbook, PolicyRule, setVersionActive, uploadPlaybookVersion } from '../../api/playbooks';

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function CompanyPlaybook({ user }: { user: AuthUser }) {
  const admin = canManagePlaybooks(user);
  const [playbooks, setPlaybooks] = useState<Playbook[]>([]);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [rulePreviews, setRulePreviews] = useState<Record<number, PolicyRule[]>>({});

  const refresh = useCallback(async () => {
    setPlaybooks(await listPlaybooks());
  }, []);

  useEffect(() => {
    refresh().catch((reason: unknown) => setError(reason instanceof Error ? reason.message : 'Could not load playbooks.')).finally(() => setLoading(false));
  }, [refresh]);

  async function perform(action: () => Promise<unknown>, message: string) {
    setBusy(true); setError(''); setNotice('');
    try { await action(); await refresh(); setNotice(message); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'The request could not be completed.'); }
    finally { setBusy(false); }
  }

  async function submitCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await perform(async () => { await createPlaybook(name, description); setName(''); setDescription(''); }, 'Playbook created. Upload its first version to continue.');
  }

  async function inspectRules(playbookId: number, versionId: number) {
    setError('');
    try {
      const rules = await listPlaybookRules(playbookId, versionId);
      setRulePreviews((current) => ({ ...current, [versionId]: rules }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not load extracted rules.');
    }
  }

  return <>
    <p className="eyebrow">COMPANY PLAYBOOK</p><h1>Company Playbook</h1>
    <p className="lede">Manage the negotiation guidance used to review vendor agreements.</p>
    {error && <p className="form-error playbook-message" role="alert">{error}</p>}
    {notice && <p className="playbook-notice" role="status">{notice}</p>}
    {admin && <form className="playbook-create" onSubmit={submitCreate}>
      <div><h2>Add a playbook</h2><p>Create a playbook, then upload a source document.</p></div>
      <label>Playbook name<input required minLength={2} maxLength={200} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Standard vendor terms" /></label>
      <label>Description <span>(optional)</span><textarea maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="How this guidance should be used" /></label>
      <button className="primary-button" disabled={busy}>Create playbook <span>＋</span></button>
    </form>}
    <div className="playbook-list-heading"><h2>Playbooks</h2><span>{playbooks.length} {playbooks.length === 1 ? 'playbook' : 'playbooks'}</span></div>
    {loading ? <div className="empty-card"><p>Loading playbooks…</p></div> : playbooks.length === 0 ?
      <div className="empty-card"><div className="empty-symbol">▤</div><h2>No playbooks added</h2><p>{admin ? 'Create a playbook above and upload your negotiation guidance.' : 'Active company playbooks will appear here.'}</p></div> :
      <div className="playbook-cards">{playbooks.map((playbook) => <article className="playbook-card" key={playbook.id}>
        <header><div><h3>{playbook.name}</h3><p>{playbook.description || 'No description provided.'}</p></div>{admin && <button className="danger-button" disabled={busy} onClick={() => { if (window.confirm(`Delete “${playbook.name}” and its inactive versions?`)) void perform(() => deletePlaybook(playbook.id), 'Playbook deleted.'); }}>Delete</button>}</header>
        {admin && <label className="upload-control">Upload a new version <input aria-label={`Upload a new version for ${playbook.name}`} type="file" accept=".pdf,.docx,.md,.txt" disabled={busy} onChange={(e) => { const file = e.target.files?.[0]; if (file) void perform(() => uploadPlaybookVersion(playbook.id, file), 'Version uploaded as a draft.'); e.currentTarget.value = ''; }} /><small>PDF, DOCX, Markdown, or TXT · up to 25 MB</small></label>}
        {playbook.versions.length === 0 ? <p className="no-versions">No versions uploaded yet.</p> : <div className="version-list">{playbook.versions.map((version) => <div className="version-row" key={version.id}>
          <div className="version-main"><strong>Version {version.version_number}</strong><span>{version.original_filename} · {formatSize(version.byte_size)}</span><small>Extraction: {version.extraction_status.replaceAll('_', ' ')}{version.extracted_page_count > 0 ? ` · ${version.extracted_page_count} pages` : ''}{version.embedding_provider ? ` · ${version.embedding_provider}` : ''}</small>{version.error_message && <small className="extraction-error">{version.error_message}</small>}</div>
          <span className={`version-status status-${version.status}`}>{version.status}</span>
          <div className="version-actions"><button className="subtle-button" disabled={busy || (user.role !== 'ADMIN' && version.status !== 'active')} onClick={() => void perform(() => downloadPlaybookVersion(playbook.id, version), 'Download started.')}>Download</button>{admin && <button className="subtle-button" disabled={busy} onClick={() => void perform(async () => { const result = await extractPlaybookVersion(playbook.id, version.id); if (result.extraction_status !== 'completed') throw new Error(result.error_message ?? 'Extraction failed.'); }, 'Text extraction completed.')}>{version.extraction_status === 'completed' ? 'Re-extract' : version.extraction_status === 'failed' ? 'Retry extraction' : 'Extract text'}</button>}{version.extraction_status === 'completed' && <button className="subtle-button" onClick={() => void inspectRules(playbook.id, version.id)}>{rulePreviews[version.id] ? 'Refresh rules' : 'Inspect rules'}</button>}{admin && version.status !== 'active' && <button className="subtle-button" disabled={busy || version.extraction_status !== 'completed'} onClick={() => void perform(() => setVersionActive(playbook.id, version.id, true), 'Version activated.')}>Activate</button>}{admin && version.status === 'active' && <button className="subtle-button" disabled={busy} onClick={() => void perform(() => setVersionActive(playbook.id, version.id, false), 'Version deactivated.')}>Deactivate</button>}</div>
          {rulePreviews[version.id] && <div className="rule-preview">{rulePreviews[version.id].length === 0 ? <p>No rules were extracted.</p> : rulePreviews[version.id].map((rule) => <article key={rule.id}><strong>{rule.title}</strong><small>{rule.section}{rule.source_page ? ` · Page ${rule.source_page}` : ''}</small><p>{rule.rule_text}</p></article>)}</div>}
        </div>)}</div>}
      </article>)}</div>}
    <p className="playbook-footnote">Development mode uses deterministic placeholder vectors. Configure the OpenAI embedding provider and extract a playbook version again to use semantic retrieval.</p>
  </>;
}
