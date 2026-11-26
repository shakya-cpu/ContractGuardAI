import { useEffect, useState } from 'react';
import { NavLink, useSearchParams } from 'react-router-dom';
import { Contract, deleteReview, Finding, listContracts, listReviewFindings, listReviews, Review } from '../../api/contracts';

type HistoryRecord = { review: Review; contractName: string; contractFilename: string; decisionStatus: Contract['decision_status']; decisionNote: string | null; decidedAt: string | null };

export default function ReviewHistory({ isAdmin }: { isAdmin: boolean }) {
  const [searchParams] = useSearchParams();
  const requestedReviewId = Number(searchParams.get('reviewId'));
  const [records, setRecords] = useState<HistoryRecord[]>([]);
  const [findings, setFindings] = useState<Record<number, Finding[]>>({});
  const [expanded, setExpanded] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyReview, setBusyReview] = useState<number | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    Promise.all([listReviews(), listContracts()])
      .then(([reviews, contracts]) => {
        if (!active) return;
        const contractsById = new Map<number, Contract>(contracts.map((contract) => [contract.id, contract]));
        setRecords(reviews.map((review) => {
          const contract = contractsById.get(review.contract_id);
          return {
            review,
            contractName: contract?.name ?? `Contract #${review.contract_id}`,
            contractFilename: contract?.original_filename ?? '',
            decisionStatus: contract?.decision_status ?? null,
            decisionNote: contract?.decision_note ?? null,
            decidedAt: contract?.decided_at ?? null,
          };
        }));
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : 'Could not load review history.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  async function loadFindings(reviewId: number) {
    if (findings[reviewId]) return;
    setBusyReview(reviewId);
    setError('');
    try {
      const result = await listReviewFindings(reviewId);
      setFindings((current) => ({ ...current, [reviewId]: result }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not load findings.');
    } finally {
      setBusyReview(null);
    }
  }

  useEffect(() => {
    if (!Number.isInteger(requestedReviewId) || requestedReviewId < 1 || !records.some(({ review }) => review.id === requestedReviewId)) return;
    setExpanded(requestedReviewId);
    document.getElementById(`review-history-${requestedReviewId}`)?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
    void loadFindings(requestedReviewId);
  }, [requestedReviewId, records]);

  async function toggleFindings(reviewId: number) {
    if (expanded === reviewId) { setExpanded(null); return; }
    setExpanded(reviewId);
    await loadFindings(reviewId);
  }

  async function removeReview(reviewId: number) {
    if (!window.confirm(`Delete review #${reviewId} and its findings? This cannot be undone. The deletion will be recorded in the audit trail.`)) return;
    setError('');
    setBusyReview(reviewId);
    try {
      await deleteReview(reviewId);
      setRecords((current) => current.filter(({ review }) => review.id !== reviewId));
      setFindings((current) => { const next = { ...current }; delete next[reviewId]; return next; });
      if (expanded === reviewId) setExpanded(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not delete the review.');
    } finally {
      setBusyReview(null);
    }
  }

  return <>
    <p className="eyebrow">AUDIT TRAIL</p>
    <h1>Review History</h1>
    <p className="lede">Return to reviews, their findings, and the playbook version used.</p>
    {error && <p className="form-error playbook-message" role="alert">{error}</p>}
    {loading ? <section className="empty-card"><p>Loading review history…</p></section> : records.length === 0 ?
      <section className="empty-card"><div className="empty-symbol">◷</div><h2>No reviews yet</h2><p>Reviews you start from a contract will appear here, including queued, failed, and completed reviews.</p><NavLink className="primary-button" to="/contracts">Go to Contract Review <span>→</span></NavLink></section> :
      <section className="history-list" aria-label="Reviews">
        {records.map(({ review, contractName, contractFilename, decisionStatus, decisionNote, decidedAt }) => <article className="history-card" id={`review-history-${review.id}`} key={review.id}>
          <header><div><p className="history-contract">{contractName}</p><small>{contractFilename}</small></div><span className={`version-status status-${review.status}`}>{review.status}</span></header>
          <div className="history-meta"><span>Review #{review.id}</span><span>Playbook version {review.playbook_version_id}</span><span>{new Date(review.created_at).toLocaleString()}</span></div>
          {decisionStatus && <div className="history-contract-outcome"><span className={`decision-status decision-${decisionStatus}`}>{decisionStatus.replaceAll('_', ' ')}</span>{decidedAt && <small>Final decision recorded {new Date(decidedAt).toLocaleString()}</small>}{decisionNote && <p>{decisionNote}</p>}</div>}
          {review.error_message && <p className="contract-error history-error">{review.error_message}</p>}
          <div className="history-actions"><button className="subtle-button history-toggle" onClick={() => void toggleFindings(review.id)} disabled={busyReview === review.id}>
            {busyReview === review.id ? 'Please wait…' : expanded === review.id ? 'Hide findings' : 'View findings'}
          </button>{isAdmin && <button className="danger-button history-delete" onClick={() => void removeReview(review.id)} disabled={busyReview === review.id || review.status === 'evaluating'} title={review.status === 'evaluating' ? 'An evaluation in progress cannot be deleted' : undefined}>Delete review</button>}</div>
          {expanded === review.id && <div className="history-findings">
            {findings[review.id] ? findings[review.id].length === 0 ? <p>No findings have been generated for this review yet.</p> : findings[review.id].map((finding) => <article className="finding-card" key={finding.id}>
              <div className="finding-heading"><strong>{finding.risk_level.replaceAll('_', ' ')}</strong><small>{finding.evaluation_provider} · confidence {finding.confidence.toFixed(2)}</small></div>
              <p><b>Issue:</b> {finding.issue}</p><p><b>Exposure:</b> {finding.exposure}</p><p><b>Playbook position:</b> {finding.policy_position}</p><p><b>AI recommended action:</b> {finding.recommended_action}</p>{finding.edited_recommendation && <p><b>Reviewer revised recommendation:</b> {finding.edited_recommendation}</p>}
              {finding.evidence.map((evidence) => <blockquote key={evidence.id}>“{evidence.quoted_text}”<cite>{evidence.source_section}{evidence.source_page ? ` · Page ${evidence.source_page}` : ''}</cite></blockquote>)}
              <div className="history-decision-summary"><strong>Reviewer decision: {finding.status.replaceAll('_', ' ')}</strong>{finding.edited_recommendation && <p><b>Revised recommendation:</b> {finding.edited_recommendation}</p>}{finding.reviewer_note && <p><b>Reviewer note:</b> {finding.reviewer_note}</p>}{finding.reviewed_at && <small>Decision recorded {new Date(finding.reviewed_at).toLocaleString()}</small>}</div>
            </article>) : <p>Findings are not available yet.</p>}
          </div>}
        </article>)}
      </section>}
  </>;
}
