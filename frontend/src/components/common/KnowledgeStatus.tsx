/**
 * KnowledgeStatus — freshness pill + "Update knowledge" button shown in
 * each assistant's header (DevBot, SprintForge).
 *
 * Polls `/api/knowledge/status` every 30s while the panel is mounted, and
 * every 5s while a refresh is in progress, so the pill stays accurate
 * without a websocket.
 */
import { useEffect, useMemo } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Database, Loader2, RefreshCw, AlertCircle, CheckCircle2 } from 'lucide-react';
import {
  getKnowledgeStatus,
  refreshKnowledge,
  type KnowledgeStatus as Status,
} from '@/api/knowledge';

interface Props {
  /** Visual accent — matches the parent assistant theme. */
  tone?: 'sprintforge' | 'devbot';
}

function formatAge(iso: string | null | undefined): string {
  if (!iso) return 'never updated';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return 'never updated';
  const diffMs = Date.now() - d.getTime();
  const min = Math.floor(diffMs / 60_000);
  if (min < 1) return 'just now';
  if (min < 60) return `${min}m ago`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}h ago`;
  const day = Math.floor(hr / 24);
  return `${day}d ago`;
}

function summary(s: Status | undefined): string {
  if (!s) return '';
  if (!s.configured) return 'Knowledge index not configured';
  if (s.in_progress) return 'Updating knowledge…';
  if (s.status === 'never') return 'Knowledge never indexed';
  if (s.status === 'error') return `Error · ${formatAge(s.completed_at)}`;
  return `Updated ${formatAge(s.completed_at)} · ${s.doc_count} docs`;
}

export default function KnowledgeStatus({ tone = 'sprintforge' }: Props) {
  const qc = useQueryClient();

  const statusQ = useQuery({
    queryKey: ['knowledge-status'],
    queryFn: getKnowledgeStatus,
    refetchInterval: (q) => {
      const data = q.state.data as Status | undefined;
      return data?.in_progress ? 5_000 : 30_000;
    },
    staleTime: 5_000,
  });

  const refresh = useMutation({
    mutationFn: refreshKnowledge,
    onSuccess: (data) => {
      qc.setQueryData(['knowledge-status'], data);
    },
  });

  // Eagerly poll for ~2s after kicking off so the pill flips to "Updating…" fast.
  useEffect(() => {
    if (!refresh.isPending) return;
    const t = setInterval(() => {
      qc.invalidateQueries({ queryKey: ['knowledge-status'] });
    }, 1500);
    return () => clearInterval(t);
  }, [refresh.isPending, qc]);

  const s = statusQ.data;
  const busy = !!s?.in_progress || refresh.isPending;
  const tooltip = useMemo(() => {
    if (!s) return 'Loading…';
    if (!s.configured) {
      return 'Set AZURE_SEARCH_ENDPOINT and AZURE_SEARCH_KEY in .env to enable Foundry IQ.';
    }
    const parts: string[] = [];
    parts.push(`Index: ${s.index_name}`);
    if (s.project) parts.push(`Project: ${s.project}`);
    if (s.completed_at) parts.push(`Last run: ${new Date(s.completed_at).toLocaleString()}`);
    if (s.by_kind && Object.keys(s.by_kind).length > 0) {
      const breakdown = Object.entries(s.by_kind)
        .map(([k, v]) => `${k}: ${v}`)
        .join(', ');
      parts.push(`Docs: ${breakdown}`);
    }
    if (s.error) parts.push(`Error: ${s.error}`);
    return parts.join('\n');
  }, [s]);

  const Icon = !s
    ? Database
    : busy
      ? Loader2
      : s.status === 'error'
        ? AlertCircle
        : s.status === 'ok'
          ? CheckCircle2
          : Database;

  const stateClass = !s
    ? 'is-idle'
    : busy
      ? 'is-busy'
      : s.status === 'error'
        ? 'is-error'
        : s.status === 'ok'
          ? 'is-ok'
          : 'is-idle';

  return (
    <div className={`kb-pill kb-${tone} ${stateClass}`} title={tooltip}>
      <Icon size={12} className={busy ? 'kb-spin' : ''} />
      <span className="kb-text">{summary(s)}</span>
      <button
        type="button"
        className="kb-refresh"
        onClick={() => refresh.mutate()}
        disabled={busy || !s?.configured}
        title={busy ? 'Refresh in progress' : 'Update knowledge from Azure DevOps'}
        aria-label="Update knowledge"
      >
        <RefreshCw size={12} className={busy ? 'kb-spin' : ''} />
        <span>Update</span>
      </button>
    </div>
  );
}
