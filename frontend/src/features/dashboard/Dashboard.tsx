import { useEffect, useState } from 'react';
import { ActivePlaybook, Contract, listActivePlaybooks, listContracts, listReviews, Review } from '../../api/contracts';

type DashboardData = {
  contracts: Contract[];
  playbooks: ActivePlaybook[];
  reviews: Review[];
};

export default function Dashboard() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState('');
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    let active = true;
    Promise.all([listContracts(), listActivePlaybooks(), listReviews()])
      .then(([contracts, playbooks, reviews]) => {
        if (active) setData({ contracts, playbooks, reviews });
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : 'Could not load dashboard metrics.');
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  const approvedCount = data?.contracts.filter((contract) => contract.decision_status === 'approved' || contract.status === 'completed').length ?? 0;
  const activePlaybooks = data?.playbooks ?? [];
  const activeReviewCount = data?.reviews.filter((review) => review.status === 'queued' || review.status === 'evaluating').length ?? 0;
  const loading = data === null && !error;

  function contractStatus(contract: Contract): { label: string; className: string } {
    if (contract.decision_status === 'approved') return { label: 'Completed', className: 'completed' };
    if (contract.decision_status === 'approved_with_changes') return { label: 'Approved with changes', className: 'approved_with_changes' };
    if (contract.decision_status === 'rejected') return { label: 'Rejected', className: 'rejected' };
    if (contract.decision_status === 'escalated') return { label: 'Escalated', className: 'escalated' };
    return { label: contract.status.replaceAll('_', ' '), className: contract.status };
  }

  return <>
    <div className="dashboard-title-row"><div><p className="eyebrow">WORKSPACE OVERVIEW</p><h1>Dashboard</h1><p className="lede">A quick view of your contract review workspace.</p></div><time className="dashboard-current-time" dateTime={now.toISOString()}><span>Current date &amp; time</span>{now.toLocaleString()}</time></div>
    {error && <p className="form-error dashboard-error" role="alert">{error}</p>}
    <section className="dashboard-panels" aria-label="Workspace summary">
      <article className="dashboard-panel">
        <div className="dashboard-panel-heading"><span className="dashboard-icon">▣</span><h2>Approved contracts</h2></div>
        <strong className="dashboard-metric">{loading ? '—' : approvedCount}</strong>
        <p>{approvedCount === 1 ? 'Contract completed' : 'Contracts completed'}</p>
      </article>
      <article className="dashboard-panel">
        <div className="dashboard-panel-heading"><span className="dashboard-icon">▤</span><h2>Active playbook</h2></div>
        <strong className={`dashboard-playbook-count${activePlaybooks.length ? '' : ' empty'}`}>{loading ? '—' : activePlaybooks.length}</strong>
        {loading ? <p>Loading playbooks…</p> : activePlaybooks.length ? <ul className="dashboard-playbook-list">{activePlaybooks.map(({ playbook, version }) => <li key={version.id} title={`${playbook.name} · Version ${version.version_number}`}><span>{playbook.name}</span><small>Version {version.version_number}</small></li>)}</ul> : <p>No active playbook</p>}
      </article>
      <article className="dashboard-panel">
        <div className="dashboard-panel-heading"><span className="dashboard-icon">◷</span><h2>Contract reviews in progress</h2></div>
        <strong className="dashboard-metric">{loading ? '—' : activeReviewCount}</strong>
        <p>{activeReviewCount === 1 ? 'Review awaiting completion' : 'Reviews awaiting completion'}</p>
      </article>
    </section>
    <section className="dashboard-contract-section" aria-labelledby="dashboard-contracts-title">
      <header><div><h2 id="dashboard-contracts-title">Contracts</h2><p>Contract ownership, status, and duration details.</p></div><span>{loading ? '—' : `${data?.contracts.length ?? 0} ${data?.contracts.length === 1 ? 'contract' : 'contracts'}`}</span></header>
      {loading ? <p className="dashboard-table-message">Loading contracts…</p> : !data?.contracts.length ? <p className="dashboard-table-message">No contracts uploaded yet.</p> : <div className="dashboard-table-scroll"><table className="dashboard-contract-table">
        <thead><tr><th scope="col">Contract ID</th><th scope="col">Contract name</th><th scope="col">Assigned to</th><th scope="col">Status</th><th scope="col">Contract duration</th></tr></thead>
        <tbody>{data.contracts.map((contract) => {
          const status = contractStatus(contract);
          return <tr key={contract.id}>
            <td className="dashboard-contract-id">#CT{String(contract.id).padStart(3, '0')}</td>
            <td className="dashboard-contract-name">{contract.name}</td>
            <td>{contract.assigned_to ?? 'Unassigned'}</td>
            <td><span className={`contract-status-chip status-${status.className}`}>{status.label}</span></td>
            <td>{contract.contract_duration ?? 'Not specified'}</td>
          </tr>;
        })}</tbody>
      </table></div>}
    </section>
  </>;
}
