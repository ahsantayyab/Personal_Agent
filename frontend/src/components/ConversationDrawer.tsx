import type { Conversation } from "../api/chat";
import { Icon } from "./Icon";

interface ConversationDrawerProps {
  conversations: Conversation[];
  activeId: number | null;
  onOpen: (id: number) => void;
  onDelete: (id: number) => void;
  onClose: () => void;
}

function formatWhen(iso: string): string {
  const date = new Date(iso);
  const today = new Date();
  const sameDay = date.toDateString() === today.toDateString();
  return sameDay
    ? date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString([], { day: "numeric", month: "short" });
}

export function ConversationDrawer({
  conversations,
  activeId,
  onOpen,
  onDelete,
  onClose,
}: ConversationDrawerProps) {
  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside
        className="drawer"
        aria-label="Conversation history"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="drawer-header">
          <h2>History</h2>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Close history">
            <Icon name="close" size={20} />
          </button>
        </div>

        {conversations.length === 0 ? (
          <p className="muted drawer-empty">No conversations yet.</p>
        ) : (
          <ul className="drawer-list">
            {conversations.map((conversation) => (
              <li key={conversation.id} className={conversation.id === activeId ? "active" : ""}>
                <button
                  type="button"
                  className="drawer-item"
                  onClick={() => onOpen(conversation.id)}
                >
                  <span className="drawer-title">{conversation.title}</span>
                  <span className="drawer-time">{formatWhen(conversation.updated_at)}</span>
                </button>
                <button
                  type="button"
                  className="icon-button danger"
                  aria-label={`Delete "${conversation.title}"`}
                  onClick={() => {
                    if (window.confirm(`Delete "${conversation.title}"? This cannot be undone.`)) {
                      onDelete(conversation.id);
                    }
                  }}
                >
                  <Icon name="trash" size={18} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>
    </div>
  );
}
