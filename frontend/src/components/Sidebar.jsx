import React from 'react';
import { MessageCircle, ListChecks, AudioLines, Brain, Monitor, Cpu, Settings, Plus } from 'lucide-react';

const views = [
  ['chat', 'Chat', MessageCircle], ['tasks', 'Tasks', ListChecks],
  ['memory', 'Memory', Brain], ['voice', 'Voice', AudioLines],
  ['remote', 'Devices', Monitor], ['system', 'System', Cpu], ['settings', 'Settings', Settings],
];

export default function Sidebar({ currentView, setCurrentView, systemStatus, pendingApprovalsCount, onResetConversation }) {
  return <aside>
    <header><span className="star">&#10022;</span> NOVA <small>2.0</small></header>
    <button className="primary" onClick={onResetConversation}><Plus size={18}/> New chat</button>
    <nav aria-label="Workspace">{views.map(([id, label, Icon]) =>
      <button key={id} aria-current={id === currentView ? 'page' : undefined} onClick={() => setCurrentView(id)}>
        <Icon size={18}/>{label}{id === 'tasks' && pendingApprovalsCount > 0 && <b>{pendingApprovalsCount}</b>}
      </button>)}</nav>
    <footer>{systemStatus ? 'Local service connected' : 'Service unavailable'}
      {systemStatus && <p>CPU {Math.round(systemStatus.cpu_percent)}% / RAM {Math.round(systemStatus.ram_percent)}%</p>}
    </footer>
  </aside>;
}
