import { useEffect, useRef, useState } from "react";
import { Composer } from "../components/Composer";
import { ConversationDrawer } from "../components/ConversationDrawer";
import { Icon } from "../components/Icon";
import { MessageBubble } from "../components/MessageBubble";
import type { AiStatus } from "../api/ai";
import { useChat } from "../hooks/useChat";
import { useVoice, type SpeechStream } from "../hooks/voice";

function greeting(date = new Date()): string {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

const SUGGESTIONS = [
  "Aaj kya karna hai?",
  "Kal 10 baje research paper karna hai",
  "YouTube pe Atif Aslam ke songs search karo",
];

function AiBanner({ status }: { status: AiStatus | null }) {
  if (!status || (status.available && status.model_installed)) return null;
  return (
    <div className="banner" role="alert">
      {!status.available
        ? "Alexa's AI model isn't reachable. Make sure the Ollama app is running."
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

  const sendNow = (text: string, viaVoice: boolean) => {
    voiceTurnRef.current = viaVoice;
    void chat.send(text);
  };
  const send = sendNow;

  // Hands-free: everything the user says arrives here (queued while a reply is running).
  const musicHintRef = useRef(false);
  const streamingRef = useRef(chat.streaming);
  streamingRef.current = chat.streaming;
  const sendRef = useRef(sendNow);
  sendRef.current = sendNow;
  const voiceQueue = useRef<string[]>([]);
  const { setUtteranceHandler } = voice;
  useEffect(() => {
    setUtteranceHandler((text) => {
      if (window.location.hash && window.location.hash !== "#/chat") window.location.hash = "#/chat";
      if (streamingRef.current) voiceQueue.current.push(text);
      else sendRef.current(text, true);
    });
    return () => setUtteranceHandler(null);
  }, [setUtteranceHandler]);

  // Normal replies are spoken while they stream in, sentence by sentence (much faster).
  const speechRef = useRef<SpeechStream | null>(null);
  const spokenLenRef = useRef(0);
  useEffect(() => {
    if (!chat.streaming || !lastMessage || lastMessage.role !== "assistant") return;
    if (lastMessage.intent !== "chat") return;
    if (!voiceTurnRef.current && !voice.settings.speakReplies) return;
    if (!speechRef.current) {
      speechRef.current = voice.beginSpeech();
      spokenLenRef.current = 0;
    }
    speechRef.current.push(lastMessage.content.slice(spokenLenRef.current));
    spokenLenRef.current = lastMessage.content.length;
  }, [chat.streaming, lastMessage, voice]);

  // When a reply finishes: speak it (voice turn or "always speak"), then send any queued speech.
  useEffect(() => {
    const finished = wasStreamingRef.current && !chat.streaming;
    wasStreamingRef.current = chat.streaming;
    if (!finished) return;
    const viaVoice = voiceTurnRef.current;
    voiceTurnRef.current = false;

    if (speechRef.current) {
      // Already being spoken while it streamed: speak the rest (or stop if it failed).
      const stream = speechRef.current;
      speechRef.current = null;
      if (lastMessage?.content) stream.push(lastMessage.content.slice(spokenLenRef.current));
      void stream.end();
    } else if (lastMessage?.role === "assistant" && lastMessage.status === "complete") {
      const action = lastMessage.action;
      const shouldSpeak = viaVoice || voice.settings.speakReplies;
      if (action?.kind === "youtube_play" && action.status === "done") {
        // A song is starting: only "Alexa, …" (or "pause karo") counts until it ends, so lyrics
        // aren't commands. Say so once, otherwise Alexa seems to ignore the user.
        if (voice.mode !== "off") {
          const seconds = Number(action.result?.duration) || null;
          if (!musicHintRef.current) {
            musicHintRef.current = true;
            void voice.speak("Chala diya. Gaane ke dauran pehle Alexa boliye, phir apni baat.").then(() =>
              voice.setMusicMode(true, seconds),
            );
          } else {
            voice.setMusicMode(true, seconds);
          }
        }
      } else if (action?.kind === "media" && action.status === "done") {
        // The effect speaks for itself; talking over the music would be annoying.
      } else if (shouldSpeak) {
        const text =
          action?.kind === "youtube_results" && action.status === "done"
            ? "Ye rahi list. Kaunsa chalaun? Number boliye, jaise teesra wala."
            : lastMessage.content;
        void voice.speak(text);
      }
    }

    const next = voiceQueue.current.shift();
    if (next) sendRef.current(next, true);
  }, [chat.streaming, lastMessage, voice]);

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
              I'm Alexa. Tell me your tasks and I'll remember them and remind you on time.
              {voice.canListen && voice.mode === "off" && " Tap 🎤 once and just talk — I'll keep listening."}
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
              onActionResult={(text) => {
                if (voice.settings.speakReplies || voice.mode !== "off") void voice.speak(text);
              }}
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
