import type { Action } from "./actions";
import { apiGet, apiRequest, ApiError, CLIENT_HEADERS, errorFromResponse } from "./client";
import { SseParser } from "./sse";

export type MessageStatus = "complete" | "interrupted" | "error";

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  status: MessageStatus;
  model: string | null;
  created_at: string;
  /** Approval card attached to this message ("Kya mein ye kaam kar loon?"). */
  action?: Action | null;
}

export interface Conversation {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[];
}

export const listConversations = () => apiGet<Conversation[]>("/chat/conversations");
export const getConversation = (id: number) =>
  apiGet<ConversationDetail>(`/chat/conversations/${id}`);
export const createConversation = () =>
  apiRequest<Conversation>("POST", "/chat/conversations");
export const deleteConversation = (id: number) =>
  apiRequest<void>("DELETE", `/chat/conversations/${id}`);

export interface StreamHandlers {
  onUserMessage: (message: ChatMessage, conversationTitle: string) => void;
  onToken: (text: string) => void;
  onIntent?: (kind: string) => void;
  onDone: (message: ChatMessage | null) => void;
  onError: (error: string, message: ChatMessage | null) => void;
}

/**
 * Send a message and stream Alexa's reply. Resolves when the stream ends.
 * Abort `signal` to stop generation; the partial reply is kept by the server.
 */
export async function streamMessage(
  conversationId: number,
  content: string,
  handlers: StreamHandlers,
  signal: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`/api/chat/conversations/${conversationId}/messages`, {
      method: "POST",
      headers: { ...CLIENT_HEADERS, "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify({ content }),
      credentials: "same-origin",
      signal,
    });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new ApiError("Cannot reach Alexa server", null);
  }
  if (!response.ok) throw await errorFromResponse(response);
  if (!response.body) throw new ApiError("Streaming is not supported by this browser", null);

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  const parser = new SseParser();
  let finished = false;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    for (const { event, data } of parser.push(value)) {
      const payload = JSON.parse(data);
      switch (event) {
        case "user_message":
          handlers.onUserMessage(payload.message, payload.conversation_title);
          break;
        case "intent":
          handlers.onIntent?.(payload.kind);
          break;
        case "token":
          handlers.onToken(payload.text);
          break;
        case "done":
          finished = true;
          handlers.onDone(payload.message);
          break;
        case "error":
          finished = true;
          handlers.onError(payload.error, payload.message);
          break;
      }
    }
  }

  if (!finished) handlers.onError("Connection to Alexa was lost.", null);
}
