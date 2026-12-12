import type { Action } from "../api/actions";
import type { UiMessage } from "../hooks/useChat";
import { ActionCard } from "./ActionCard";
import { Markdown } from "./Markdown";

interface MessageBubbleProps {
  message: UiMessage;
  onActionChange?: (action: Action) => void;
  onActionResult?: (text: string) => void;
}

export function MessageBubble({ message, onActionChange, onActionResult }: MessageBubbleProps) {
  if (message.role === "user") {
    return (
      <div className="message message-user">
        <div className="bubble">{message.content}</div>
      </div>
    );
  }

  const waiting = message.pending && !message.content;
  return (
    <div className="message message-assistant" aria-busy={message.pending || undefined}>
      <div className="avatar" aria-hidden="true" />
      <div className="bubble">
        {waiting ? (
          <span className="typing" aria-label="Alexa is thinking">
            <span />
            <span />
            <span />
          </span>
        ) : (
          <Markdown text={message.content} />
        )}
        {message.action && (
          <ActionCard
            action={message.action}
            onChange={(action) => onActionChange?.(action)}
            onResult={onActionResult}
          />
        )}
        {message.status === "interrupted" && <p className="message-note">Stopped</p>}
        {message.status === "error" && (
          <p className="message-note error" role="alert">
            {message.error ?? "Alexa couldn't finish this reply."}
          </p>
        )}
      </div>
    </div>
  );
}
