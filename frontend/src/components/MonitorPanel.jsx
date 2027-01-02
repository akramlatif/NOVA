import React from 'react';
import { Activity, ArrowUpRight, HardDrive, Radar, ShieldCheck } from 'lucide-react';

export default function MonitorPanel({ status, approvals, openTasks, openSystem }) {
  const disk = status?.disk_percent;
  const agents = status?.running_agents;
  return <section className="monitor" aria-label="System overview">
    <section>
      <h2><HardDrive size={16}/> Storage</h2>
      <div className="dial" style={{ '--used': Number.isFinite(disk) ? disk + '%' : '0%' }}>
        <strong>{Number.isFinite(disk) ? Math.round(disk) + '%' : '—'}</strong>
        <small>Used</small>
      </div>
      <p>{Number.isFinite(status?.disk_free_gb) ? status.disk_free_gb.toFixed(1) + ' GB free' : 'Storage unavailable'}</p>
      <button onClick={openSystem}>System details <ArrowUpRight size={15}/></button>
    </section>
    <section>
      <h2><Activity size={16}/> Activity</h2>
      <div>Active tasks <b>{status?.active_tasks ?? '—'}</b></div>
      <div>Running agents <b>{agents?.length ?? '—'}</b></div>
      {agents?.map(agent => <p key={agent}><Radar size={14}/> {agent.replaceAll('_', ' ')}</p>)}
    </section>
    <section>
      <h2><ShieldCheck size={16}/> Permissions</h2>
      <div>Awaiting review <b>{approvals ?? '—'}</b></div>
      <button onClick={openTasks}>Review tasks <ArrowUpRight size={15}/></button>
    </section>
  </section>;
}
