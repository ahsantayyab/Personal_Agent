import { useEffect, useRef, useState } from "react";
import { Composer } from "../components/Composer";
import { ConversationDrawer } from "../components/ConversationDrawer";
import { Icon } from "../components/Icon";
import { MessageBubble } from "../components/MessageBubble";
import type { AiStatus } from "../api/ai";
import { useChat } from "../hooks/useChat";
import { useVoice } from "../hooks/voice";

function greeting(date = new Date()): string {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

const SUGGESTIONS = [
  "Aaj kya karna hai?",
  "Kal 10 baje research paper karna hai",
  "YouTube pe lo-fi study music chalao",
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
  const voice = useVoice();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const voiceTurnRef = useRef(false);
  const wasStreamingRef = useRef(false);
  const aiReady = aiStatus === null || (aiStatus.available && aiStatus.model_installed);

  const lastMessage = chat.messages.at(-1);
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [chat.messages.length, lastMessage?.content]);

  // Speak the reply when it finishes, if the user spoke (or always speaks replies).
  useEffect(() => {
    const finished = wasStreamingRef.current && !chat.streaming;
    wasStreamingRef.current = chat.streaming;
    if (!finished || !lastMessage || lastMessage.role !== "assistant") return;
    if ((voiceTurnRef.current || voice.settings.speakReplies) && lastMessage.status === "complete") {
      voice.speak(lastMessage.content);
    }
    voiceTurnRef.current = false;
  }, [chat.streaming, lastMessage, voice]);

  const send = (text: string, viaVoice: boolean) => {
    voiceTurnRef.current = viaVoice;
    void chat.send(text);
  };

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
            <p>
              I'm AURA. Tell me your tasks and I'll remember them and remind you on time.
              {voice.canListen && " Tap 🎤 to talk."}
            </p>
            <div className="suggestions">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  className="suggestion"
                  disabled={!aiReady}
                  onClick={() => send(suggestion, false)}
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        ) : (
          chat.messages.map((message) => (
            <MessageBubble
              key={message.id}
              message={message}
              onActionChange={chat.updateAction}
              onActionResult={(text) => voice.settings.speakReplies && voice.speak(text)}
            />
          ))
        )}
      </div>

      <Composer
        streaming={chat.streaming}
        disabled={!aiReady}
        onSend={send}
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
