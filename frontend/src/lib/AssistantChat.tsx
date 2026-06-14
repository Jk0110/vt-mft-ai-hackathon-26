/**
 * Shared chat state for the floating Project Assistant.
 *
 * Lives ABOVE FloatingAssistant so the popover and fullscreen renderings
 * (which are mounted in different DOM subtrees) share the same messages,
 * conversation id, and composer input. Without this, switching between
 * minimized and maximized views remounts ProjectAssistant and wipes the
 * in-memory conversation.
 */
import { createContext, useContext, useMemo, useState } from 'react';
import type { Dispatch, ReactNode, SetStateAction } from 'react';
import type { ChatMessage } from '@/api/assistant';

export const WELCOME: ChatMessage = {
  role: 'assistant',
  content:
    "Hi — I'm your **SprintForge Assistant**, your AI Scrum Master. Ask me about sprint health, blockers, workload, or any work item — I'll answer with live Azure DevOps data and direct ticket links.\n\nTry:\n- *How's the current sprint tracking?*\n- *Who's overloaded this sprint?*\n- *What are the blockers right now?*\n- *Show me ticket 143*\n- *Generate a sprint health report*",
};

export const DEVBOT_WELCOME: ChatMessage = {
  role: 'assistant',
  content:
    "Hey there! 👋 I'm **DevBot**, your AI developer assistant. I'm here to help you with code quality, security, reviews, and best practices.\n\nI can help you with:\n- 🔍 **Code Review** — Get AI-powered feedback on your PRs\n- 🛡️ **Security Scanning** — Find vulnerabilities in your code\n- ✨ **Best Practices** — Review code against industry standards\n- 📚 **Documentation** — Generate wikis from your code\n\nJust ask me anything about your code, or use the tools above to get started!",
};

interface AssistantChatValue {
  messages: ChatMessage[];
  setMessages: Dispatch<SetStateAction<ChatMessage[]>>;
  conversationId: string | undefined;
  setConversationId: Dispatch<SetStateAction<string | undefined>>;
  input: string;
  setInput: Dispatch<SetStateAction<string>>;
  resetChat: (welcomeMessage?: ChatMessage) => void;
}

const AssistantChatContext = createContext<AssistantChatValue | undefined>(undefined);

export function AssistantChatProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME]);
  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [input, setInput] = useState('');

  const value = useMemo<AssistantChatValue>(
    () => ({
      messages,
      setMessages,
      conversationId,
      setConversationId,
      input,
      setInput,
      resetChat: (welcomeMessage = WELCOME) => {
        setConversationId(undefined);
        setMessages([welcomeMessage]);
      },
    }),
    [messages, conversationId, input],
  );

  return (
    <AssistantChatContext.Provider value={value}>{children}</AssistantChatContext.Provider>
  );
}

export function useAssistantChat(): AssistantChatValue {
  const ctx = useContext(AssistantChatContext);
  if (!ctx) {
    throw new Error('useAssistantChat must be used within an AssistantChatProvider');
  }
  return ctx;
}
