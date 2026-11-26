import { FormEvent, useEffect, useState } from 'react';
import { Contract, decideContract } from '../../api/contracts';

type Decision = 'approved' | 'approved_with_changes' | 'rejected' | 'escalated';
const labels: Record<Decision, string> = {
  approved: 'Approved',
  approved_with_changes: 'Approved with changes',
  rejected: 'Rejected',
  escalated: 'Escalated for further review',
};

export default function ContractDecision({ contract, onUpdated }: { contract: Contract; onUpdated: (contract: Contract) => void }) {
  const [decision, setDecision] = useState<Decision | ''>(contract.decision_status ?? '');
  const [note, setNote] = useState(contract.decision_note ?? '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setDecision(contract.decision_status ?? '');
    setNote(contract.decision_note ?? '');
  }, [contract.decision_status, contract.decision_note]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!decision) return;
    setSaving(true);
    setError('');
    try {
      onUpdated(await decideContract(contract.id, { decision, note }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not save the final contract decision.');
    } finally {
      setSaving(false);
    }
  }

  return <section className="final-decision-panel">
    <div className="final-decision-heading"><div><h3>Final contract decision</h3><p>Record the outcome after reviewing the findings.</p></div>{contract.decision_status && <span className={`decision-status decision-${contract.decision_status}`}>{labels[contract.decision_status]}</span>}</div>
    {contract.decision_status === 'approved' ? <div className="approval-lock" role="note"><strong>Final approval is locked</strong><p>This contract outcome and its reviewer decisions can no longer be changed. Starting another review is also disabled.</p>{contract.decision_note && <p><b>Decision note:</b> {contract.decision_note}</p>}{contract.decided_at && <small className="decision-timestamp">Approved {new Date(contract.decided_at).toLocaleString()}</small>}</div> : <form onSubmit={(event) => void submit(event)}>
      <label>Outcome<select required value={decision} onChange={(event) => setDecision(event.target.value as Decision | '')}>
        <option value="">Choose final outcome</option>
        {(Object.keys(labels) as Decision[]).map((value) => <option value={value} key={value}>{labels[value]}</option>)}
      </select></label>
      <label>Decision note <span>(optional)</span><textarea maxLength={4000} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Summarize the rationale or conditions" /></label>
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="primary-button" type="submit" disabled={saving || !decision}>{saving ? 'Saving outcome…' : contract.decision_status ? 'Update final decision' : 'Save final decision'}</button>
      {contract.decided_at && <small className="decision-timestamp">Recorded {new Date(contract.decided_at).toLocaleString()}</small>}
    </form>}
  </section>;
}
