import { api } from './client';

export interface AssistantReply {
  conversation_id: string;
  reply: string;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  ts?: string;
}

export interface ConversationSummary {
  conversation_id: string;
  title: string;
  created_at?: string;
  updated_at?: string;
  message_count: number;
}

export interface Conversation {
  conversation_id: string;
  title: string;
  created_at?: string;
  updated_at?: string;
  messages: ChatMessage[];
}

/** Send a message; pass `conversationId` to continue an existing chat. */
export async function askAssistant(
  message: string,
  conversationId?: string,
): Promise<AssistantReply> {
  const { data } = await api.post<AssistantReply>(`/api/assistant/chat`, {
    message,
    conversation_id: conversationId,
  });
  return data;
}

/** List the current user's saved conversations (newest first). */
export async function listConversations(): Promise<ConversationSummary[]> {
  const { data } = await api.get<ConversationSummary[]>(`/api/assistant/conversations`);
  return data;
}

/** Fetch the full message log for one conversation. */
export async function getConversation(conversationId: string): Promise<Conversation> {
  const { data } = await api.get<Conversation>(
    `/api/assistant/conversations/${encodeURIComponent(conversationId)}`,
  );
  return data;
}

/** Permanently delete one of the current user's conversations. */
export async function deleteConversation(conversationId: string): Promise<void> {
  await api.delete(`/api/assistant/conversations/${encodeURIComponent(conversationId)}`);
}
