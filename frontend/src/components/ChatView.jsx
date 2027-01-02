import React, { useState, useEffect, useRef } from 'react';
import { ArrowUp, ArrowUpRight, CalendarDays, Lightbulb, Mail, MessagesSquare, Mic, Trash2, Volume2 } from 'lucide-react';
import MonitorPanel from './MonitorPanel';
import NovaOrb from './NovaOrb';
import { api } from '../api';

const suggestions = [
  [CalendarDays, 'Plan my day', 'Help me plan my day around these priorities: '],
  [Lightbulb, 'Explain a concept', 'Explain this concept with a simple example: '],
  [Mail, 'Draft an email', 'Help me draft an email about '],
];

function readable(message) {
  if (message.role !== 'assistant') return message.content;
  try {
    const saved = JSON.parse(message.content);
    return saved.requested_action || saved.execution_plan?.join(' ') || message.content;
  } catch { return message.content; }
}

export default function ChatView({ conversations, activeConversationId: id, setActiveConversationId: select,
  refreshConversations, onNotify, openTasks, status, approvals, openSystem, drafts, setDrafts }) {
  const [messages, setMessages] = useState([]);
  const [mode, setMode] = useState('chat');
  const [busy, setBusy] = useState('');
  const [speak, setSpeak] = useState(false);
  const draft = drafts.get(id)?.[mode] || '';
  function setDraft(value) {
    setDrafts(old => {
      const next = new Map(old);
      const entry = { ...old.get(id) };
      entry[mode] = typeof value === 'function' ? value(entry[mode] || '') : value;
      if (entry.chat || entry.task) next.set(id, entry);
      else next.delete(id);
      return next;
    });
  }
  const input = useRef(null);
  const end = useRef(null);
  const current = useRef(id);
  useEffect(() => {
    current.current = id;
    return () => { current.current = undefined; };
  }, [id]);

  useEffect(() => {
    let live = true;
    setMode('chat');
    setMessages([]);
    if (id) api.getConversation(id).then(data => {
      if (live) setMessages(data.messages);
    }).catch(error => onNotify(error.message, 'error'));
    return () => { live = false; };
  }, [id]);

  useEffect(() => { end.current?.scrollIntoView(); }, [messages, busy]);

  async function send(event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setBusy(mode === 'chat' ? 'Thinking...' : 'Submitting...');
    try {
      if (mode === 'task') {
        await api.submitTask(text);
        setDraft(old => old === draft ? '' : old);
        if (current.current === id) openTasks();
        return;
      }
      const reply = await api.sendChat(text, id, speak);
      setDraft(old => old === draft ? '' : old);
      if (current.current === id) {
        select(reply.conversation_id);
        setMessages(old => [...old, { role: 'user', content: text }, { role: 'assistant', content: reply.message }]);
        if (speak && !reply.spoken) onNotify('Speech output unavailable', 'warning');
      }
      await refreshConversations();
    } catch (error) { onNotify(error.message, 'error'); }
    finally { setBusy(''); }
  }

  async function dictate() {
    if (!window.confirm('Speech recognition sends audio to Google. Record a draft now?')) return;
    setBusy('Listening...');
    try {
      const result = await api.voiceListen();
      if (current.current !== id) return;
      if (result.has_text) setDraft(old => [old, result.transcript].filter(Boolean).join(' '));
      else onNotify('No speech detected', 'warning');
    } catch (error) { onNotify(error.message, 'error'); }
    finally { setBusy(''); }
  }

  async function remove() {
    if (!window.confirm('Delete this conversation?')) return;
    try {
      setBusy('Deleting...');
      await api.deleteConversation(id);
      setDrafts(old => {
        const next = new Map(old);
        next.delete(id);
        return next;
      });
      if (current.current === id) select(null);
      await refreshConversations();
    } catch (error) { onNotify(error.message, 'error'); }
    finally { setBusy(''); }
  }

  return <section className="chat">
    <header>
      <MessagesSquare size={19} aria-hidden="true"/>
      <select disabled={!!busy} aria-label="Conversation" value={id || ''} onChange={e => select(e.target.value || null)}>
        <option value="">New conversation</option>
        {conversations.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}
      </select>
      {id && <button aria-label="Delete conversation" disabled={!!busy} onClick={remove}><Trash2 size={17}/></button>}
      <span className="service" data-online={!!status}>{status ? 'Online' : 'Offline'}</span>
    </header>
    <div className="thread" role="log">
      {!messages.length && <div className="intro">
        <NovaOrb/>
        <h1>How can I <span>help you?</span></h1>
        <p>{mode === 'chat' ? 'Ask a question or start with an idea below.' : 'Describe what you want NOVA to do on this computer.'}</p>
        {mode === 'chat' && <div className="suggestions">
          {suggestions.map(([Icon, title, prompt]) =>
            <button key={title} disabled={!!busy} onClick={() => {
              setDraft(prompt);
              input.current?.focus();
            }}>
              <Icon size={20}/>{title}<ArrowUpRight size={16}/>
            </button>)}
        </div>}
      </div>}
      {messages.map((m, i) => <article key={i} className={m.role}>
        <strong>{m.role === 'user' ? 'You' : 'NOVA'}</strong>{readable(m)}
      </article>)}
      {busy && <p>{busy}</p>}<div ref={end}/>
    </div>
    <form onSubmit={send}>
      <textarea ref={input} aria-label="Message" disabled={!!busy} rows="2" value={draft} placeholder={mode === 'task' ? 'Describe the task to run...' : 'Message NOVA...'}
        onChange={e => setDraft(e.target.value)} onKeyDown={e => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) send(e);
        }}/>
      <div className="actions">
        <select aria-label="Mode" disabled={!!busy} value={mode} onChange={e => setMode(e.target.value)}>
          <option value="chat">Chat</option><option value="task">Run task</option>
        </select>
        <button type="button" disabled={!!busy} aria-label="Dictate" onClick={dictate}><Mic size={18}/></button>
        {mode === 'chat' && <button type="button" aria-label="Read replies aloud" aria-pressed={speak} onClick={() => setSpeak(!speak)}><Volume2 size={18}/></button>}
        <button className="primary" aria-label="Send" disabled={!!busy || !draft.trim()}><ArrowUp size={19}/></button>
      </div>
    </form>
    <MonitorPanel status={status} approvals={approvals} openTasks={openTasks} openSystem={openSystem}/>
  </section>;
}
