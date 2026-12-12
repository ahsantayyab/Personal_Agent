import type { UiMessage } from "../hooks/useChat";
import { Markdown } from "./Markdown";

export function MessageBubble({ message }: { message: UiMessage }) {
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
          <span className="typing" aria-label="AURA is thinking">
            <span />
            <span />
            <span />
          </span>
        ) : (
          <Markdown text={message.content} />
        )}
        {message.status === "interrupted" && <p className="message-note">Stopped</p>}
        {message.status === "error" && (
          <p className="message-note error" role="alert">
            {message.error ?? "AURA couldn't finish this reply."}
          </p>
        )}
      </div>
    </div>
  );
}
