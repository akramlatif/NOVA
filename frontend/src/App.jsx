import React, { useState, useEffect } from 'react';
import Sidebar from './components/Sidebar';
import ChatView from './components/ChatView';
const TasksView = React.lazy(() => import('./components/TasksView'));
const VoiceView = React.lazy(() => import('./components/VoiceView'));
const MemoryView = React.lazy(() => import('./components/MemoryView'));
const RemoteView = React.lazy(() => import('./components/RemoteView'));
const SystemView = React.lazy(() => import('./components/SystemView'));
const SettingsView = React.lazy(() => import('./components/SettingsView'));
import { api } from './api';

export default function App() {
  const [currentView, setCurrentView] = useState('chat');
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [systemStatus, setSystemStatus] = useState(null);
  const [pendingApprovals, setPendingApprovals] = useState(null);

  const [drafts, setDrafts] = useState(() => new Map());
  const [session, setSession] = useState(0);
  const [notification, setNotification] = useState(null);

  useEffect(() => {
    fetchInitialData();
    const interval = setInterval(pollTelemetry, 5000);
    return () => clearInterval(interval);
  }, []);

  const fetchInitialData = async () => {
    try {
      const [convs, status, apprs] = await Promise.all([
        api.getConversations().catch(() => []),
        api.getSystemStatus().catch(() => null),
        api.getApprovals().catch(() => null),
      ]);
      setConversations(convs || []);
      if (convs && convs.length > 0) {
        setActiveConversationId(convs[0].id);
      }
      setSystemStatus(status);
      setPendingApprovals(apprs);
    } catch (err) {
      console.error(err);
    }
  };

  const pollTelemetry = async () => {
    if (document.hidden) return;
    try {
      const [status, apprs] = await Promise.all([
        api.getSystemStatus().catch(() => null),
        api.getApprovals().catch(() => null),
      ]);
      setSystemStatus(status);
      setPendingApprovals(apprs);
    } catch (err) {
      // background poll error silent
    }
  };

  const notify = (message, type = 'info') => {
    setNotification({ message, type, id: Date.now() });
    setTimeout(() => {
      setNotification((prev) => (prev?.message === message ? null : prev));
    }, 4000);
  };

  const handleResetConversation = () => {
    setDrafts(old => {
      const next = new Map(old);
      next.delete(null);
      return next;
    });
    setSession(value => value + 1);
    setActiveConversationId(null);
    setCurrentView('chat');
    notify('Started new conversation session', 'info');
  };

  const refreshConversations = async () => {
    try {
      const convs = await api.getConversations();
      setConversations(convs || []);
    } catch (err) {
      console.error(err);
    }
  };

  const getNotificationColor = (type) => {
    switch (type) {
      case 'success': return 'var(--accent-emerald)';
      case 'error': return 'var(--accent-rose)';
      case 'warning': return 'var(--accent-amber)';
      default: return 'var(--accent-cyan)';
    }
  };

  return (
    <div className="workspace">
      {/* Sidebar Navigation */}
      <Sidebar
        currentView={currentView}
        setCurrentView={setCurrentView}
        systemStatus={systemStatus}
        pendingApprovalsCount={pendingApprovals?.length ?? 0}
        onResetConversation={handleResetConversation}
      />

      {/* Main View Container */}
      <main style={{ flex: 1, height: '100%', overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <React.Suspense fallback={<p role="status">Loading view...</p>}>
        {currentView === 'chat' && (
          <ChatView key={session} drafts={drafts} setDrafts={setDrafts}
            status={systemStatus}
            approvals={pendingApprovals?.length}
            openSystem={() => setCurrentView("system")}
            openTasks={() => setCurrentView("tasks")}
            conversations={conversations}
            activeConversationId={activeConversationId}
            setActiveConversationId={setActiveConversationId}
            refreshConversations={refreshConversations}
            onNotify={notify}
          />
        )}
        {currentView === 'tasks' && <TasksView onNotify={notify} />}
        {currentView === 'voice' && <VoiceView onNotify={notify} />}
        {currentView === 'memory' && <MemoryView onNotify={notify} />}
        {currentView === 'remote' && <RemoteView onNotify={notify} />}
        {currentView === 'system' && <SystemView onNotify={notify} />}
        {currentView === 'settings' && <SettingsView onNotify={notify} />}
        </React.Suspense>
      </main>

      {/* Notification Toast */}
      {notification && (
        <div role="status" style={{
          position: 'fixed',
          bottom: '24px',
          right: '24px',
          backgroundColor: 'var(--bg-secondary)',
          border: `1px solid ${getNotificationColor(notification.type)}`,
          boxShadow: '0 4px 20px rgba(0,0,0,0.4)',
          borderRadius: '8px',
          padding: '12px 18px',
          display: 'flex',
          alignItems: 'center',
          gap: '10px',
          zIndex: 1000,
          animation: 'fadeIn 0.2s ease',
        }}>
          <div style={{
            width: '8px',
            height: '8px',
            borderRadius: '50%',
            backgroundColor: getNotificationColor(notification.type),
          }} />
          <span style={{ fontSize: '13px', color: '#fff', fontWeight: 500 }}>
            {notification.message}
          </span>
        </div>
      )}
    </div>
  );
}
