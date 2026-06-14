import { useMemo, useRef, useState, useEffect } from 'react';
import { useMutation } from '@tanstack/react-query';
import { RefreshCcw, Send, Sparkles } from 'lucide-react';
import { execChat } from '@/api/executive';
import Card from '@/components/common/Card';
import MarkdownView from '@/components/common/MarkdownView';
import Spinner from '@/components/common/Spinner';
import type { ChatTurn } from '@/types';

interface Props {
  project: string;
}

const DEFAULT_SUGGESTIONS = [
  'Give me a 60-second status update I can share with leadership.',
  'What are the biggest risks to delivering this sprint on time?',
  'Which milestones are at risk in the next 30 days?',
  'How is team capacity tracking against the plan? Who is overloaded?',
  'How are we tracking against the hours budget? Are we over or under?',
  'What broke in the build pipeline this week and where should I focus?',
  'What is coming up next sprint that leadership should be aware of?',
];

const GREETING: ChatTurn = {
  role: 'assistant',
  content:
    "Hi — I'm **ExecPulse**. I have a live snapshot of your DevOps project, team, milestones, builds and hours. Ask me anything you'd ask in a leadership review.",
};

export default function ExecChat({ project }: Props) {
  const [history, setHistory] = useState<ChatTurn[]>([GREETING]);
  const [draft, setDraft] = useState('');
  const scrollRef = useRef<HTMLDivElement>(null);

  const mutation = useMutation({
    mutationFn: (message: string) => execChat({ project, message, history }),
    onSuccess: (resp, message) => {
      setHistory((h) => [
        ...h,
        { role: 'user', content: message },
        { role: 'assistant', content: resp.answer },
      ]);
    },
  });

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: 'smooth',
    });
  }, [history, mutation.isPending]);

  const send = (text?: string) => {
    const value = (text ?? draft).trim();
    if (!value || mutation.isPending) return;
    setDraft('');
    mutation.mutate(value);
  };

  const suggestions = useMemo(() => DEFAULT_SUGGESTIONS, []);
  const showSuggestions = history.length <= 1 && !mutation.isPending;

  return (
    <Card
      title="Ask ExecPulse"
      right={
        <button
          className="btn btn-ghost"
          onClick={() => setHistory([GREETING])}
          disabled={mutation.isPending || history.length <= 1}
          title="Reset conversation"
        >
          <RefreshCcw size={14} /> Reset
        </button>
      }
    >
      <div className="exec-chat">
        <div className="exec-chat-scroll" ref={scrollRef}>
          {history.map((t, i) => (
            <div key={i} className={`exec-chat-bubble ${t.role}`}>
              {t.role === 'assistant' ? (
                <MarkdownView markdown={t.content} />
              ) : (
                t.content
              )}
            </div>
          ))}
          {mutation.isPending && (
            <div className="exec-chat-bubble assistant">
              <Spinner label="ExecPulse is analysing the dashboard…" />
            </div>
          )}
          {mutation.isError && (
            <div className="exec-chat-bubble assistant" style={{ color: 'var(--danger)' }}>
              {(mutation.error as Error).message}
            </div>
          )}
        </div>

        {showSuggestions && (
          <div className="exec-chat-suggestions">
            <div className="exec-chat-suggestions-label">
              <Sparkles size={13} /> Try a quick question
            </div>
            <div className="exec-chat-chips">
              {suggestions.map((s) => (
                <button
                  key={s}
                  type="button"
                  className="exec-chat-chip"
                  onClick={() => send(s)}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="exec-chat-composer">
          <textarea
            className="input exec-chat-input"
            placeholder='Ask about delivery, builds, team, hours, milestones…'
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            rows={2}
          />
          <button
            className="btn btn-primary"
            disabled={!draft.trim() || mutation.isPending}
            onClick={() => send()}
          >
            <Send size={16} /> Ask
          </button>
        </div>
      </div>
    </Card>
  );
}

