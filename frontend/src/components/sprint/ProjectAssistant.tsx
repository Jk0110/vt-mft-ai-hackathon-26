import { useEffect, useRef } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bot,
  History,
  MessageSquarePlus,
  Send,
  Trash2,
  User as UserIcon,
} from 'lucide-react';
import {
  askAssistant,
  deleteConversation,
  getConversation,
  listConversations,
  type ConversationSummary,
} from '@/api/assistant';
import Spinner from '@/components/common/Spinner';
import MarkdownView from '@/components/common/MarkdownView';
import KnowledgeStatus from '@/components/common/KnowledgeStatus';
import { useAssistantChat, WELCOME } from '@/lib/AssistantChat';
import type { ChatMessage } from '@/api/assistant';

interface Props {
  /** When true, show the history sidebar (used in the full-screen view). */
  fullscreen?: boolean;
  /** Display name shown in the chat header. Defaults to "SprintForge Assistant". */
  title?: string;
  /** Welcome message shown in new conversations. Defaults to SprintForge welcome. */
  welcomeMessage?: ChatMessage;
  /** Theme accent for the knowledge pill. Defaults to sprintforge. */
  knowledgeTone?: 'sprintforge' | 'devbot';
}

function formatStamp(iso?: string): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  return sameDay
    ? d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString([], { month: 'short', day: 'numeric' });
}

export default function ProjectAssistant({ 
  fullscreen = false, 
  title = 'SprintForge Assistant',
  welcomeMessage = WELCOME,
  knowledgeTone = 'sprintforge',
}: Props) {
  const qc = useQueryClient();
  const {
    messages,
    setMessages,
    conversationId,
    setConversationId,
    input,
    setInput,
    resetChat,
  } = useAssistantChat();
  const scrollerRef = useRef<HTMLDivElement>(null);

  // Set the correct welcome message on mount if we're showing the initial state
  useEffect(() => {
    // Only update if showing initial state without a conversation
    if (!conversationId && messages.length === 1 && messages[0].role === 'assistant') {
      // Check if it's different from the welcome message we want
      if (messages[0].content !== welcomeMessage.content) {
        setMessages([welcomeMessage]);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []); // Only run on mount

  // History list — only meaningful when the sidebar is shown, but cheap.
  const historyQ = useQuery({
    queryKey: ['assistant-conversations'],
    queryFn: listConversations,
    staleTime: 30_000,
  });

  // Load a previously-saved conversation into the chat pane.
  const loadConvo = useMutation({
    mutationFn: (id: string) => getConversation(id),
    onSuccess: (convo) => {
      setConversationId(convo.conversation_id);
      setMessages(
        convo.messages.length
          ? convo.messages.map((m) => ({ ...m }))
          : [welcomeMessage],
      );
    },
  });

  const send = useMutation({
    mutationFn: (text: string) => askAssistant(text, conversationId),
    onMutate: (text) => {
      setMessages((m) => [
        ...m,
        { role: 'user', content: text, ts: new Date().toISOString() },
      ]);
      setInput('');
    },
    onSuccess: (data) => {
      setConversationId(data.conversation_id);
      setMessages((m) => [
        ...m,
        { role: 'assistant', content: data.reply, ts: new Date().toISOString() },
      ]);
      qc.invalidateQueries({ queryKey: ['assistant-conversations'] });
    },
    onError: (err: unknown) => {
      const msg = err instanceof Error ? err.message : 'Something went wrong.';
      setMessages((m) => [
        ...m,
        {
          role: 'assistant',
          content: `I couldn't get an answer just now. (${msg})`,
          ts: new Date().toISOString(),
        },
      ]);
    },
  });

  const removeConvo = useMutation({
    mutationFn: (id: string) => deleteConversation(id),
    onSuccess: (_v, id) => {
      qc.invalidateQueries({ queryKey: ['assistant-conversations'] });
      if (id === conversationId) startNewChat();
    },
  });

  // Auto-scroll on new messages / streaming spinner
  useEffect(() => {
    scrollerRef.current?.scrollTo({
      top: scrollerRef.current.scrollHeight,
      behavior: 'smooth',
    });
  }, [messages, send.isPending]);

  function handleSend() {
    const text = input.trim();
    if (!text || send.isPending) return;
    send.mutate(text);
  }

  function startNewChat() {
    resetChat(welcomeMessage);
  }

  function pickConvo(id: string) {
    if (id === conversationId) return;
    loadConvo.mutate(id);
  }

  return (
    <aside className={`pa-chat ${fullscreen ? 'pa-chat-full' : ''}`}>
      {fullscreen && (
        <HistorySidebar
          items={historyQ.data ?? []}
          loading={historyQ.isLoading || loadConvo.isPending}
          activeId={conversationId}
          onPick={pickConvo}
          onNew={startNewChat}
          onDelete={(id) => removeConvo.mutate(id)}
        />
      )}

      <div className="pa-chat-main">
        <div className="pa-chat-header">
          <div className="pa-chat-title">
            <div className="pa-chat-avatar">
              <Bot size={14} />
            </div>
            <div>
              <div className="pa-chat-name">{title}</div>
              <div className="pa-chat-status">
                <span className="pa-status-dot" /> Online
              </div>
            </div>
          </div>
          <div className="pa-chat-header-actions">
            <KnowledgeStatus tone={knowledgeTone} />
            <button
              className="pa-chat-icon-btn"
              onClick={startNewChat}
              title="Start a new conversation"
            >
              <MessageSquarePlus size={14} />
            </button>
          </div>
        </div>

        <div className="pa-chat-scroll" ref={scrollerRef}>
          {messages.map((m, i) => (
            <div key={`${m.ts ?? i}-${i}`} className={`pa-msg pa-msg-${m.role}`}>
              <div className="pa-msg-avatar">
                {m.role === 'user' ? <UserIcon size={12} /> : <Bot size={12} />}
              </div>
              <div className="pa-msg-bubble">
                <MarkdownView markdown={m.content} />
              </div>
            </div>
          ))}
          {send.isPending && (
            <div className="pa-msg pa-msg-assistant">
              <div className="pa-msg-avatar"><Bot size={12} /></div>
              <div className="pa-msg-bubble pa-msg-typing">
                <Spinner label="Thinking…" />
              </div>
            </div>
          )}
        </div>

        <div className="pa-chat-composer">
          <textarea
            className="pa-chat-input"
            placeholder="Ask about sprint health, blockers, workload, or a ticket…"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            disabled={send.isPending}
            rows={2}
          />
          <button
            className="pa-chat-send"
            onClick={handleSend}
            disabled={!input.trim() || send.isPending}
            title="Send (Enter)"
          >
            <Send size={14} />
          </button>
        </div>
      </div>
    </aside>
  );
}

interface HistoryProps {
  items: ConversationSummary[];
  loading: boolean;
  activeId?: string;
  onPick: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
}

function HistorySidebar({ items, loading, activeId, onPick, onNew, onDelete }: HistoryProps) {
  return (
    <div className="pa-history">
      <div className="pa-history-header">
        <div className="pa-history-title">
          <History size={14} /> <span>Your conversations</span>
        </div>
        <button className="pa-history-new" onClick={onNew} title="New chat">
          <MessageSquarePlus size={14} />
          <span>New</span>
        </button>
      </div>
      <div className="pa-history-list">
        {loading && <div className="pa-history-empty">Loading…</div>}
        {!loading && items.length === 0 && (
          <div className="pa-history-empty">
            No saved chats yet. Ask your first question to start one.
          </div>
        )}
        {items.map((c) => (
          <div
            key={c.conversation_id}
            className={`pa-history-item ${c.conversation_id === activeId ? 'is-active' : ''}`}
          >
            <button
              className="pa-history-item-main"
              onClick={() => onPick(c.conversation_id)}
              title={c.title}
            >
              <div className="pa-history-item-title">{c.title || 'Untitled'}</div>
              <div className="pa-history-item-meta">
                <span>{c.message_count} msg</span>
                <span>·</span>
                <span>{formatStamp(c.updated_at)}</span>
              </div>
            </button>
            <button
              className="pa-history-item-delete"
              onClick={(e) => {
                e.stopPropagation();
                if (confirm('Delete this conversation?')) onDelete(c.conversation_id);
              }}
              title="Delete conversation"
              aria-label="Delete conversation"
            >
              <Trash2 size={12} />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
