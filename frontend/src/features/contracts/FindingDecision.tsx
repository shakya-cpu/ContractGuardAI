import { FormEvent, useEffect, useState } from 'react';
import { Finding, updateFindingDecision } from '../../api/contracts';

type Decision = 'accepted' | 'rejected' | 'edited' | 'legal_review';

const decisionLabels: Record<Decision, string> = {
  accepted: 'Accept finding',
  rejected: 'Reject finding',
  edited: 'Edit recommendation',
  legal_review: 'Send to legal review',
};

export default function FindingDecision({ finding, onUpdated, locked = false }: { finding: Finding; onUpdated: (finding: Finding) => void; locked?: boolean }) {
  const currentDecision = ['accepted', 'rejected', 'edited', 'legal_review'].includes(finding.status) ? finding.status as Decision : '';
  const [decision, setDecision] = useState<Decision | ''>(currentDecision);
  const [note, setNote] = useState(finding.reviewer_note ?? '');
  const [editedRecommendation, setEditedRecommendation] = useState(finding.edited_recommendation ?? '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const existing = ['accepted', 'rejected', 'edited', 'legal_review'].includes(finding.status) ? finding.status as Decision : '';
    setDecision(existing);
    setNote(finding.reviewer_note ?? '');
    setEditedRecommendation(finding.edited_recommendation ?? '');
  }, [finding]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!decision) { setError('Choose a decision.'); return; }
    setSaving(true);
    setError('');
    try {
      const updated = await updateFindingDecision(finding.id, {
        decision,
        note,
        ...(decision === 'edited' ? { edited_recommendation: editedRecommendation } : {}),
      });
      onUpdated(updated);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not save the reviewer decision.');
    } finally {
      setSaving(false);
    }
  }

  if (locked) return <aside className="finding-decision decision-locked" role="note">
    <div className="decision-heading"><strong>Reviewer decision locked</strong><span className={`decision-status decision-${finding.status}`}>{finding.status.replaceAll('_', ' ')}</span></div>
    <p>The contract has final approval, so this finding decision can no longer be changed.</p>
    {finding.reviewer_note && <p><b>Reviewer note:</b> {finding.reviewer_note}</p>}
    {finding.reviewed_at && <small className="decision-timestamp">Recorded {new Date(finding.reviewed_at).toLocaleString()}</small>}
  </aside>;

  return <form className="finding-decision" onSubmit={(event) => void submit(event)}>
    <div className="decision-heading"><strong>Reviewer decision</strong><span className={`decision-status decision-${finding.status}`}>{finding.status.replaceAll('_', ' ')}</span></div>
    <label>Decision<select required value={decision} onChange={(event) => setDecision(event.target.value as Decision | '')}>
      <option value="">Choose a decision</option>
      {(Object.keys(decisionLabels) as Decision[]).map((value) => <option value={value} key={value}>{decisionLabels[value]}</option>)}
    </select></label>
    {decision === 'edited' && <label>Revised recommendation<textarea required maxLength={4000} value={editedRecommendation} onChange={(event) => setEditedRecommendation(event.target.value)} placeholder="Enter the recommendation for the negotiation team" /></label>}
    <label>Reviewer note <span>(optional)</span><textarea maxLength={4000} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Add context for the decision" /></label>
    {error && <p className="form-error" role="alert">{error}</p>}
    <button className="subtle-button" type="submit" disabled={saving || !decision || (decision === 'edited' && !editedRecommendation.trim())}>{saving ? 'Saving decision…' : finding.reviewed_at ? 'Update decision' : 'Save decision'}</button>
    {finding.reviewed_at && <small className="decision-timestamp">Last updated {new Date(finding.reviewed_at).toLocaleString()}</small>}
  </form>;
}
