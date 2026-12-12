import { useVoice } from "../hooks/voice";

const LABELS = {
  listening: "Sun rahi hoon — bas boliye",
  muted: "Mute hai — “Alexa suno” bolein",
  speaking: "Bol rahi hoon…",
} as const;

/** Shows what hands-free voice is doing, with quick controls. Hidden when voice is off. */
export function VoiceBar() {
  const voice = useVoice();
  if (voice.mode === "off") {
    // Listening was on but stopped (e.g. a mic error): say why and offer to start again.
    if (!voice.error && !voice.settings.handsFree) return null;
    return (
      <div className="voice-bar voice-off" role="alert">
        <span className="voice-dot" aria-hidden="true" />
        <span className="voice-label">{voice.error ?? "Main abhi nahi sun rahi."}</span>
        {voice.canListen && (
          <button type="button" className="voice-button" onClick={voice.startHandsFree}>
            🎤 Suno
          </button>
        )}
      </div>
    );
  }

  return (
    <div className={`voice-bar voice-${voice.mode}`} role="status" aria-live="polite">
      <span className="voice-dot" aria-hidden="true" />
      <span className="voice-label">
        {LABELS[voice.mode]}
        {voice.error && voice.mode === "listening" && <span className="voice-hint"> · {voice.error}</span>}
        {voice.musicMode && voice.mode === "listening" && (
          <span className="voice-hint"> · Music mode: “Alexa, …” se shuru karein</span>
        )}
      </span>
      {voice.mode === "speaking" ? (
        <button type="button" className="voice-button" onClick={voice.stopSpeaking}>
          Stop
        </button>
      ) : (
        <button
          type="button"
          className="voice-button"
          onClick={voice.mode === "muted" ? voice.unmute : voice.mute}
        >
          {voice.mode === "muted" ? "Unmute" : "Mute"}
        </button>
      )}
      {voice.musicMode && (
        <button type="button" className="voice-button" onClick={() => voice.setMusicMode(false)}>
          Music mode off
        </button>
      )}
    </div>
  );
}
