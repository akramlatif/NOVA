import React, { useState, useEffect, useRef } from 'react';
import { ArrowUp, Mic, Trash2, Volume2 } from 'lucide-react';
import NovaOrb from './NovaOrb';
import { api } from '../api';

function readable(message) {
  if (message.role !== 'assistant') return message.content;
  try {
    const saved = JSON.parse(message.content);
    return saved.requested_action || saved.execution_plan?.join(' ') || message.content;
  } catch { return message.content; }
}

export default function ChatView({ conversations, activeConversationId: id, setActiveConversationId: select,
  refreshConversations, onNotify, openTasks, drafts, setDrafts }) {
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
      <select disabled={!!busy} aria-label="Conversation" value={id || ''} onChange={e => select(e.target.value || null)}>
        <option value="">New conversation</option>
        {conversations.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}
      </select>
      {id && <button aria-label="Delete conversation" disabled={!!busy} onClick={remove}><Trash2 size={17}/></button>}
    </header>
    <div className="thread" role="log">
      {!messages.length && <div className="intro">
        <NovaOrb/>
        <h1>How can I <span>help you?</span></h1>
        <p>Ask a question or choose Task to use local tools.</p>
        {['Help me plan my day', 'Explain a concept', 'Draft an email'].map(text =>
          <button key={text} disabled={!!busy} onClick={() => setDraft(text)}>{text}</button>)}
      </div>}
      {messages.map((m, i) => <article key={i} className={m.role}>
        <strong>{m.role === 'user' ? 'You' : 'NOVA'}</strong>{readable(m)}
      </article>)}
      {busy && <p>{busy}</p>}<div ref={end}/>
    </div>
    <form onSubmit={send}>
      <textarea aria-label="Message" disabled={!!busy} rows="3" value={draft} placeholder={mode === 'task' ? 'Describe the task to run...' : 'Message NOVA...'}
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
  </section>;
}
