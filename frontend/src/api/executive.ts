import { api } from './client';
import type { ChatTurn, ExecChatResponse, ExecutiveDashboard } from '@/types';

export async function getDashboard(project: string): Promise<ExecutiveDashboard> {
  const { data } = await api.get<ExecutiveDashboard>(`/api/executive/dashboard`, {
    params: { project },
  });
  return data;
}

export async function execChat(input: {
  project: string;
  message: string;
  history: ChatTurn[];
}): Promise<ExecChatResponse> {
  const { data } = await api.post<ExecChatResponse>(`/api/executive/chat`, input);
  return data;
}
