import { Icon } from "../components/Icon";

function greeting(date = new Date()): string {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

export function ChatPage() {
  return (
    <div className="chat">
      <div className="chat-empty">
        <div className="chat-orb" aria-hidden="true" />
        <h2>{greeting()}</h2>
        <p>
          I'm AURA, your personal assistant. Conversations with a local AI model arrive in
          Milestone&nbsp;2.
        </p>
      </div>

      <form className="composer" onSubmit={(event) => event.preventDefault()}>
        <label htmlFor="message" className="visually-hidden">
          Message AURA
        </label>
        <textarea id="message" rows={1} placeholder="Message AURA…" disabled />
        <button type="submit" aria-label="Send message" disabled>
          <Icon name="send" size={20} />
        </button>
      </form>
    </div>
  );
}
