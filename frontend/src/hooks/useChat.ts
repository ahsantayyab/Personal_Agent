import { useCallback, useEffect, useRef, useState } from "react";
import { announceActionDone, type Action } from "../api/actions";
import {
  createConversation,
  deleteConversation as apiDeleteConversation,
  getConversation,
  listConversations,
  streamMessage,
  type ChatMessage,
  type Conversation,
} from "../api/chat";

export interface UiMessage extends ChatMessage {
  /** True while the assistant reply is still streaming. */
  pending?: boolean;
  /** Error text shown under a failed reply. */
  error?: string;
  /** What the server decided this message is ("chat" = streamed AI reply). */
  intent?: string;
}

let tempId = 0;
const nextTempId = () => --tempId; // negative ids never clash with database ids

function tempMessage(role: UiMessage["role"], content: string, pending = false): UiMessage {
  return {
    id: nextTempId(),
    role,
    content,
    status: "complete",
    model: null,
    created_at: new Date().toISOString(),
    pending,
  };
}

export function useChat() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const refreshConversations = useCallback(async () => {
    try {
      setConversations(await listConversations());
    } catch {
      /* the status badge already shows when the server is offline */
    }
  }, []);

  useEffect(() => {
    void refreshConversations();
    return () => abortRef.current?.abort();
  }, [refreshConversations]);

  const stop = useCallback(() => abortRef.current?.abort(), []);

  const newChat = useCallback(() => {
    stop();
    setActiveId(null);
    setMessages([]);
    setError(null);
  }, [stop]);

  const openConversation = useCallback(
    async (id: number) => {
      stop();
      setError(null);
      try {
        const detail = await getConversation(id);
        setActiveId(id);
        setMessages(detail.messages);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not open conversation");
      }
    },
    [stop],
  );

  const removeConversation = useCallback(
    async (id: number) => {
      try {
        await apiDeleteConversation(id);
        setConversations((list) => list.filter((c) => c.id !== id));
        if (id === activeId) newChat();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not delete conversation");
      }
    },
    [activeId, newChat],
  );

  const send = useCallback(
    async (text: string) => {
      const content = text.trim();
      if (!content || streaming) return;

      setError(null);
      setStreaming(true);
      const userTemp = tempMessage("user", content);
      const replyTemp = tempMessage("assistant", "", true);
      setMessages((list) => [...list, userTemp, replyTemp]);

      const updateReply = (patch: Partial<UiMessage>) =>
        setMessages((list) => list.map((m) => (m.id === replyTemp.id ? { ...m, ...patch } : m)));

      const controller = new AbortController();
      abortRef.current = controller;

      try {
        let conversationId = activeId;
        if (conversationId === null) {
          conversationId = (await createConversation()).id;
          setActiveId(conversationId);
        }

        await streamMessage(
          conversationId,
          content,
          {
            onUserMessage: (saved, title) => {
              setMessages((list) => list.map((m) => (m.id === userTemp.id ? saved : m)));
              const id = conversationId!;
              setConversations((list) => {
                const existing = list.find((c) => c.id === id);
                const updated: Conversation = existing
                  ? { ...existing, title, updated_at: saved.created_at }
                  : { id, title, created_at: saved.created_at, updated_at: saved.created_at };
                return [updated, ...list.filter((c) => c.id !== id)];
              });
            },
            onIntent: (kind) => updateReply({ intent: kind }),
            onToken: (chunk) =>
              setMessages((list) =>
                list.map((m) => (m.id === replyTemp.id ? { ...m, content: m.content + chunk } : m)),
              ),
            onDone: (saved) => {
              if (saved?.action) announceActionDone(saved.action);
              setMessages((list) =>
                list.map((m) => {
                  if (m.id === replyTemp.id) return saved ?? { ...m, pending: false };
                  // "haan kar do" by voice finished an earlier card: update that card too.
                  if (saved?.action && m.action?.id === saved.action.id) return { ...m, action: saved.action };
                  return m;
                }),
              );
            },
            onError: (message, saved) =>
              setMessages((list) =>
                list.map((m) =>
                  m.id === replyTemp.id
                    ? { ...(saved ?? m), pending: false, status: "error", error: message }
                    : m,
                ),
              ),
          },
          controller.signal,
        );
      } catch (err) {
        if (controller.signal.aborted) {
          updateReply({ pending: false, status: "interrupted" });
        } else {
          const message = err instanceof Error ? err.message : "Something went wrong";
          updateReply({ pending: false, status: "error", error: message });
        }
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
        setStreaming(false);
      }
    },
    [activeId, streaming],
  );

  const updateAction = useCallback((action: Action) => {
    setMessages((list) => list.map((m) => (m.action?.id === action.id ? { ...m, action } : m)));
  }, []);

  return {
    updateAction,
    conversations,
    activeId,
    messages,
    streaming,
    error,
    send,
    stop,
    newChat,
    openConversation,
    removeConversation,
  };
}
