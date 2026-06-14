/**
 * Foundry IQ — knowledge index API client.
 *
 * The status endpoint backs the freshness badge on each chat header.
 * The refresh endpoint kicks off an indexer run; status will report
 * `in_progress: true` until it finishes.
 */
import { api } from './client';

export interface KnowledgeStatus {
  configured: boolean;
  in_progress: boolean;
  status: 'never' | 'starting' | 'ok' | 'empty' | 'error';
  doc_count: number;
  by_kind: Record<string, number>;
  completed_at: string | null;
  started_at: string | null;
  project: string | null;
  index_name: string;
  error?: string | null;
  already_running?: boolean;
}

export async function getKnowledgeStatus(): Promise<KnowledgeStatus> {
  const { data } = await api.get<KnowledgeStatus>('/api/knowledge/status');
  return data;
}

export async function refreshKnowledge(): Promise<KnowledgeStatus> {
  const { data } = await api.post<KnowledgeStatus>('/api/knowledge/refresh', {});
  return data;
}
