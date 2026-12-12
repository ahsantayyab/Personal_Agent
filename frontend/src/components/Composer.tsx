import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useVoice } from "../hooks/voice";
import { Icon } from "./Icon";

const MAX_LENGTH = 8000;
const MAX_HEIGHT_PX = 160;

interface ComposerProps {
  streaming: boolean;
  disabled?: boolean;
  onSend: (text: string, viaVoice: boolean) => void;
  onStop: () => void;
}

/** On touch devices Enter inserts a newline; on desktop Enter sends (Shift+Enter = newline). */
const isTouch = () => window.matchMedia?.("(pointer: coarse)").matches ?? false;

export function Composer({ streaming, disabled, onSend, onStop }: ComposerProps) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);
  const voice = useVoice();

  const resize = () => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`;
  };

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    if (streaming || disabled || !text.trim()) return;
    onSend(text, false);
    setText("");
    requestAnimationFrame(resize);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing && !isTouch()) {
      event.preventDefault();
      submit();
    }
  };

  const listeningOn = voice.mode !== "off";
  const toggleMic = () => (listeningOn ? voice.stopHandsFree() : voice.startHandsFree());

  return (
    <div className="composer-wrap">
      {voice.error && (
        <p className="composer-error" role="alert">
          {voice.error}
        </p>
      )}
      <form className="composer" onSubmit={submit}>
        <label htmlFor="message" className="visually-hidden">
          Message Alexa
        </label>
        <textarea
          id="message"
          ref={ref}
          rows={1}
          value={text || (voice.mode === "listening" ? voice.interim : "")}
          maxLength={MAX_LENGTH}
          placeholder={
            disabled
              ? "Alexa's model is offline…"
              : voice.mode === "listening"
                ? "Sun rahi hoon… boliye"
                : "Message Alexa…"
          }
          disabled={disabled}
          onChange={(event) => {
            setText(event.target.value);
            resize();
          }}
          onKeyDown={onKeyDown}
        />
        {voice.canListen && (
          <button
            type="button"
            className={`mic ${voice.mode}`}
            aria-label={listeningOn ? "Turn off hands-free listening" : "Turn on hands-free listening"}
            aria-pressed={listeningOn}
            title={listeningOn ? "Hands-free is on: just talk. Click to switch off." : "Switch on hands-free: Alexa keeps listening"}
            onClick={toggleMic}
          >
            <Icon name="mic" size={20} />
          </button>
        )}
        {streaming ? (
          <button type="button" className="stop" aria-label="Stop reply" onClick={onStop}>
            <Icon name="stop" size={18} />
          </button>
        ) : (
          <button type="submit" aria-label="Send message" disabled={disabled || !text.trim()}>
            <Icon name="send" size={20} />
          </button>
        )}
      </form>
    </div>
  );
}
