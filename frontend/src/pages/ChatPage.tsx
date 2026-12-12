import { useEffect, useRef, useState } from "react";
import { Composer } from "../components/Composer";
import { ConversationDrawer } from "../components/ConversationDrawer";
import { Icon } from "../components/Icon";
import { MessageBubble } from "../components/MessageBubble";
import type { AiStatus } from "../api/ai";
import { useChat } from "../hooks/useChat";

function greeting(date = new Date()): string {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

const SUGGESTIONS = [
  "Help me plan tomorrow",
  "I need to finish my research paper by Sunday",
  "Give me a tip for staying focused",
];

function AiBanner({ status }: { status: AiStatus | null }) {
  if (!status || (status.available && status.model_installed)) return null;
  return (
    <div className="banner" role="alert">
      {!status.available
        ? "AURA's AI model isn't reachable. Make sure the Ollama app is running."
        : `The model "${status.model}" isn't installed. Run: ollama pull ${status.model}`}
    </div>
  );
}

export function ChatPage({ aiStatus }: { aiStatus: AiStatus | null }) {
  const chat = useChat();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const aiReady = aiStatus === null || (aiStatus.available && aiStatus.model_installed);

  const lastContent = chat.messages.at(-1)?.content;
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [chat.messages.length, lastContent]);

  const activeTitle = chat.conversations.find((c) => c.id === chat.activeId)?.title;

  return (
    <div className="chat">
      <div className="chat-toolbar">
        <button type="button" className="icon-button" onClick={() => setDrawerOpen(true)}>
          <Icon name="history" size={20} />
          <span>History</span>
        </button>
        <span className="chat-title" title={activeTitle}>
          {activeTitle ?? "New conversation"}
        </span>
        <button
          type="button"
          className="icon-button"
          onClick={chat.newChat}
          disabled={chat.activeId === null && chat.messages.length === 0}
        >
          <Icon name="plus" size={20} />
          <span>New</span>
        </button>
      </div>

      <AiBanner status={aiStatus} />
      {chat.error && (
        <div className="banner" role="alert">
          {chat.error}
        </div>
      )}

      <div className="chat-messages" ref={scrollRef}>
        {chat.messages.length === 0 ? (
          <div className="chat-empty">
            <div className="chat-orb" aria-hidden="true" />
            <h2>{greeting()}</h2>
            <p>I'm AURA, your personal assistant. What's on your mind?</p>
            <div className="suggestions">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  className="suggestion"
                  disabled={!aiReady}
                  onClick={() => void chat.send(suggestion)}
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        ) : (
          chat.messages.map((message) => <MessageBubble key={message.id} message={message} />)
        )}
      </div>

      <Composer
        streaming={chat.streaming}
        disabled={!aiReady}
        onSend={(text) => void chat.send(text)}
        onStop={chat.stop}
      />

      {drawerOpen && (
        <ConversationDrawer
          conversations={chat.conversations}
          activeId={chat.activeId}
          onOpen={(id) => {
            setDrawerOpen(false);
            void chat.openConversation(id);
          }}
          onDelete={(id) => void chat.removeConversation(id)}
          onClose={() => setDrawerOpen(false)}
        />
      )}
    </div>
  );
}
