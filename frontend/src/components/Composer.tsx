import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Icon } from "./Icon";

const MAX_LENGTH = 8000;
const MAX_HEIGHT_PX = 160;

interface ComposerProps {
  streaming: boolean;
  disabled?: boolean;
  onSend: (text: string) => void;
  onStop: () => void;
}

/** On touch devices Enter inserts a newline; on desktop Enter sends (Shift+Enter = newline). */
const isTouch = () => window.matchMedia?.("(pointer: coarse)").matches ?? false;

export function Composer({ streaming, disabled, onSend, onStop }: ComposerProps) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  const resize = () => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`;
  };

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    if (streaming || disabled || !text.trim()) return;
    onSend(text);
    setText("");
    requestAnimationFrame(resize);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing && !isTouch()) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <form className="composer" onSubmit={submit}>
      <label htmlFor="message" className="visually-hidden">
        Message AURA
      </label>
      <textarea
        id="message"
        ref={ref}
        rows={1}
        value={text}
        maxLength={MAX_LENGTH}
        placeholder={disabled ? "AURA's model is offline…" : "Message AURA…"}
        disabled={disabled}
        onChange={(event) => {
          setText(event.target.value);
          resize();
        }}
        onKeyDown={onKeyDown}
      />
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
  );
}
