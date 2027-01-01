import React from 'react';
import { MessageCircle, ListChecks, AudioLines, Brain, Monitor, Cpu, Settings, Plus, Orbit } from 'lucide-react';

const views = [
  ['chat', 'Chat', MessageCircle], ['tasks', 'Tasks', ListChecks],
  ['memory', 'Memory', Brain], ['voice', 'Voice', AudioLines],
  ['remote', 'Devices', Monitor], ['system', 'System', Cpu], ['settings', 'Settings', Settings],
];

export default function Sidebar({ currentView, setCurrentView, systemStatus, pendingApprovalsCount, onResetConversation }) {
  return <aside>
    <header><Orbit size={32} aria-hidden="true"/> NOVA <small>v2.0</small></header>
    <button className="primary" onClick={onResetConversation}><Plus size={18}/> New chat</button>
    <nav aria-label="Workspace"><span>Workspace</span>{views.map(([id, label, Icon]) =>
      <button key={id} aria-current={id === currentView ? 'page' : undefined} onClick={() => setCurrentView(id)}>
        <Icon size={18}/>{label}{id === 'tasks' && pendingApprovalsCount > 0 && <b>{pendingApprovalsCount}</b>}
      </button>)}</nav>
    <footer>
      <div className={systemStatus ? 'online' : ''}>
        {systemStatus ? 'Local service connected' : 'Service unavailable'}
      </div>
      {systemStatus && [['CPU', systemStatus.cpu_percent], ['RAM', systemStatus.ram_percent]].map(([label, value]) =>
        Number.isFinite(value) && <label key={label}>
          {label}<progress max="100" value={value}/>{Math.round(value)}%
        </label>)}
    </footer>
  </aside>;
}
