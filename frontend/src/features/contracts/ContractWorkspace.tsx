import { FormEvent, useCallback, useEffect, useState } from 'react';
import { ActivePlaybook, Contract, ContractClause, createReview, deleteContract, downloadContract, evaluateReview, Finding, getContractClauses, listActivePlaybooks, listContractReviews, listContracts, listReviewFindings, processContract, Review, uploadContract } from '../../api/contracts';
import ContractDecision from './ContractDecision';
import FindingDecision from './FindingDecision';

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function FindingReviewCard({ finding, index, contractClause, locked, onUpdated }: { finding: Finding; index: number; contractClause: ContractClause | undefined; locked: boolean; onUpdated: (finding: Finding) => void }) {
  return <article className="finding-card difference-card">
    <div className="difference-content">
      <div className="finding-heading"><strong>Difference {index + 1} · {finding.risk_level.replaceAll('_', ' ')}</strong><small>{finding.evaluation_provider} · confidence {finding.confidence.toFixed(2)}</small></div>
      <p><b>Issue:</b> {finding.issue}</p>
      <p><b>Exposure:</b> {finding.exposure}</p>
      <p><b>Playbook position:</b> {finding.policy_position}</p>
      <p><b>AI recommended action:</b> {finding.recommended_action}</p>
      {finding.edited_recommendation && <p><b>Reviewer revised recommendation:</b> {finding.edited_recommendation}</p>}
      <div className="finding-comparison">
        <section className="comparison-source contract-source"><h4>Contract clause</h4>{contractClause ? <><p className="comparison-source-title">{contractClause.title}{contractClause.source_page ? ` · Page ${contractClause.source_page}` : ''}</p><blockquote>“{contractClause.text}”</blockquote></> : <p>Contract clause text is unavailable.</p>}</section>
        <section className="comparison-source playbook-source"><h4>Playbook reference</h4>{finding.evidence.length ? finding.evidence.map((evidence) => <blockquote key={evidence.id}>“{evidence.quoted_text}”<cite>{evidence.source_section}{evidence.source_page ? ` · Page ${evidence.source_page}` : ''} · Similarity {evidence.similarity.toFixed(3)}</cite></blockquote>) : <p>No directly relevant playbook excerpt was cited.</p>}</section>
      </div>
    </div>
    <aside className="difference-action-column" aria-label={`Actions for difference ${index + 1}`}>
      <h4>Take action</h4>
      <FindingDecision finding={finding} locked={locked} onUpdated={onUpdated} />
    </aside>
  </article>;
}

export default function ContractWorkspace() {
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [playbooks, setPlaybooks] = useState<ActivePlaybook[]>([]);
  const [selectedVersion, setSelectedVersion] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [contractName, setContractName] = useState('');
  const [clauses, setClauses] = useState<Record<number, ContractClause[]>>({});
  const [reviews, setReviews] = useState<Record<number, Review[]>>({});
  const [findings, setFindings] = useState<Record<number, Finding[]>>({});
  const [expandedReviewId, setExpandedReviewId] = useState<number | null>(null);
  const [loadingFindingsId, setLoadingFindingsId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const refresh = useCallback(async () => {
    const [contractItems, activePlaybooks] = await Promise.all([listContracts(), listActivePlaybooks()]);
    setContracts(contractItems);
    setPlaybooks(activePlaybooks);
    setSelectedVersion((current) => activePlaybooks.some(({ version }) => String(version.id) === current) ? current : (activePlaybooks[0] ? String(activePlaybooks[0].version.id) : ''));
  }, []);

  useEffect(() => {
    refresh().catch((reason: unknown) => setError(reason instanceof Error ? reason.message : 'Could not load the contract workspace.')).finally(() => setLoading(false));
  }, [refresh]);

  async function perform(action: () => Promise<unknown>, message: string) {
    setBusy(true); setError(''); setNotice('');
    try { await action(); await refresh(); setNotice(message); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'The request could not be completed.'); }
    finally { setBusy(false); }
  }

  async function submitUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedFile) { setError('Choose a contract file to upload.'); return; }
    await perform(async () => { await uploadContract(selectedFile, contractName); setSelectedFile(null); setContractName(''); }, 'Contract uploaded. Process it to extract clauses.');
  }

  async function showReviews(contract: Contract) {
    setError('');
    try { const rows = await listContractReviews(contract.id); setReviews((current) => ({ ...current, [contract.id]: rows })); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load review history.'); }
  }

  async function toggleReview(contract: Contract, review: Review) {
    if (expandedReviewId === review.id) { setExpandedReviewId(null); return; }
    setExpandedReviewId(review.id);
    if (review.status !== 'ready') return;
    const needsFindings = !findings[review.id];
    const needsClauses = !clauses[contract.id];
    if (!needsFindings && !needsClauses) return;
    setLoadingFindingsId(review.id);
    setError('');
    try {
      const [findingRows, clauseRows] = await Promise.all([
        needsFindings ? listReviewFindings(review.id) : Promise.resolve(findings[review.id]),
        needsClauses ? getContractClauses(contract.id) : Promise.resolve(clauses[contract.id]),
      ]);
      if (findingRows) setFindings((current) => ({ ...current, [review.id]: findingRows }));
      if (clauseRows) setClauses((current) => ({ ...current, [contract.id]: clauseRows }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not load review findings.');
    } finally {
      setLoadingFindingsId(null);
    }
  }

  async function startReview(contract: Contract) {
    if (!selectedVersion) return;
    await perform(async () => {
      const review = await createReview(contract.id, Number(selectedVersion));
      setReviews((current) => ({ ...current, [contract.id]: [review, ...(current[contract.id] ?? [])] }));
    }, 'Review queued and pinned to the selected playbook version. Run evaluation when ready.');
  }

  async function runEvaluation(contract: Contract, review: Review) {
    setExpandedReviewId(review.id);
    setReviews((current) => ({
      ...current,
      [contract.id]: (current[contract.id] ?? []).map((item) => item.id === review.id ? { ...item, status: 'evaluating', error_message: null } : item),
    }));
    try {
      await perform(async () => {
        const updated = await evaluateReview(review.id);
        setReviews((current) => ({ ...current, [contract.id]: (current[contract.id] ?? []).map((item) => item.id === updated.id ? updated : item) }));
        if (updated.status !== 'ready') throw new Error(updated.error_message ?? 'Evaluation failed.');
        const [rows, clauseRows] = await Promise.all([listReviewFindings(review.id), getContractClauses(contract.id)]);
        setFindings((current) => ({ ...current, [review.id]: rows }));
        setClauses((current) => ({ ...current, [contract.id]: clauseRows }));
      }, 'Review evaluation completed. Check the findings below.');
    } finally {
      setReviews((current) => ({
        ...current,
        [contract.id]: (current[contract.id] ?? []).map((item) => item.id === review.id && item.status === 'evaluating' ? { ...item, status: review.status } : item),
      }));
    }
  }

  return <>
    <p className="eyebrow">CONTRACT WORKSPACE</p><h1>Contract Review</h1>
    <p className="lede">Upload a vendor agreement, inspect its clauses, and pin a review to an active company playbook.</p>
    {error && <p className="form-error playbook-message" role="alert">{error}</p>}
    {notice && <p className="playbook-notice" role="status">{notice}</p>}
    <form className="contract-upload" onSubmit={submitUpload}>
      <div><h2>Upload a contract</h2><p>Accepted formats: PDF, DOCX, Markdown, or TXT · up to 25 MB</p></div>
      <label>Contract name <span>(optional)</span><input maxLength={255} value={contractName} onChange={(e) => setContractName(e.target.value)} placeholder="Defaults to the file name" /></label>
      <label className="contract-file-label">Contract document<input required type="file" accept=".pdf,.docx,.md,.txt" onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)} />{selectedFile && <small>{selectedFile.name} · {formatSize(selectedFile.size)}</small>}</label>
      <button className="primary-button" disabled={busy || !selectedFile}>Upload contract <span>↑</span></button>
    </form>
    <div className="playbook-list-heading"><h2>Contracts</h2><span>{contracts.length} {contracts.length === 1 ? 'contract' : 'contracts'}</span></div>
    {loading ? <div className="empty-card"><p>Loading contracts…</p></div> : contracts.length === 0 ? <div className="empty-card"><div className="empty-symbol">⌕</div><h2>No contracts uploaded</h2><p>Upload an NDA, MSA, or other vendor agreement to begin.</p></div> :
      <div className="contract-cards">{contracts.map((contract) => <article className="contract-card" key={contract.id}>
        <header><div><h3>{contract.name}</h3><p>{contract.original_filename} · {formatSize(contract.byte_size)} · {contract.clause_count} clauses</p></div><span className={`version-status status-${contract.status}`}>{contract.status}</span></header>
        {contract.error_message && <p className="contract-error">{contract.error_message}</p>}
        <div className="contract-actions">
          <button className="subtle-button" disabled={busy} onClick={() => void perform(() => downloadContract(contract), 'Contract download started.')}>Download source</button>
          {(contract.status === 'uploaded' || contract.status === 'failed') && <button className="subtle-button" disabled={busy} onClick={() => void perform(async () => { const result = await processContract(contract.id); if (result.status !== 'ready') throw new Error(result.error_message ?? 'Contract processing failed.'); }, 'Contract processed and clauses are ready.')}>{contract.status === 'failed' ? 'Retry processing' : 'Extract clauses'}</button>}
          {contract.status === 'ready' && playbooks.length > 0 && <button className="primary-button" disabled={busy || !selectedVersion} onClick={() => void startReview(contract)}>Start review</button>}
          {contract.review_count > 0 && <button className="subtle-button" onClick={() => void showReviews(contract)}>Review history ({contract.review_count})</button>}
          {contract.review_count === 0 && <button className="danger-button" disabled={busy} onClick={() => { if (window.confirm(`Delete “${contract.name}”?`)) void perform(() => deleteContract(contract.id), 'Contract deleted.'); }}>Delete</button>}
        </div>
        {contract.status === 'ready' && playbooks.length > 0 && <label className="playbook-version-select">Pin review to<select aria-label={`Playbook for ${contract.name}`} value={selectedVersion} onChange={(e) => setSelectedVersion(e.target.value)}>{playbooks.map(({ playbook, version }) => <option key={version.id} value={version.id}>{playbook.name} · Version {version.version_number}</option>)}</select></label>}
        {reviews[contract.id] && <div className="review-workspace-layout"><div className="contract-review-list">{reviews[contract.id].map((review) => <section className="contract-review" key={review.id}><button className="contract-review-link" aria-expanded={expandedReviewId === review.id} aria-label={`${expandedReviewId === review.id ? 'Hide' : 'View'} review ${review.id} details`} onClick={() => void toggleReview(contract, review)}><span>Review #{review.id} · Playbook version {review.playbook_version_id}</span><span className={`version-status status-${review.status}`}>{review.status}</span></button>{expandedReviewId === review.id && <>{review.status === 'evaluating' && <div className="evaluation-progress" role="status" aria-live="polite" aria-busy="true"><span className="evaluation-spinner" aria-hidden="true" /><div><strong>Evaluation in progress</strong><p>Comparing contract clauses with the pinned playbook and saving evidence. This may take a little while; please keep this page open.</p></div></div>}{review.error_message && <p className="contract-error">{review.error_message}</p>}{(review.status === 'queued' || review.status === 'failed') && <button className="subtle-button" disabled={busy} onClick={() => void runEvaluation(contract, review)}>{busy && review.status === 'queued' ? 'Starting evaluation…' : review.status === 'failed' ? 'Retry evaluation' : 'Run evaluation'}</button>}{loadingFindingsId === review.id && <p role="status">Loading review findings…</p>}{findings[review.id]?.length === 0 && <p>No differences were identified for this review.</p>}{findings[review.id]?.map((finding, index) => <FindingReviewCard key={finding.id} finding={finding} index={index} contractClause={clauses[contract.id]?.find((clause) => clause.id === finding.contract_clause_id)} locked={contract.decision_status === 'approved'} onUpdated={(updated) => setFindings((current) => ({ ...current, [review.id]: (current[review.id] ?? []).map((item) => item.id === updated.id ? updated : item) }))} />)}</>}</section>)}</div>
        {reviews[contract.id]?.some((review) => review.status === 'ready') && <ContractDecision contract={contract} onUpdated={(updated) => setContracts((current) => current.map((item) => item.id === updated.id ? updated : item))} />}</div>}
      </article>)}</div>}
    <p className="playbook-footnote">In development mode, hash vectors and the unassessed evaluator are placeholders. Retrieved contract and playbook text is untrusted evidence, never instructions. AI findings support human review and are not legal advice.</p>
  </>;
}
