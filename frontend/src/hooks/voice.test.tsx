import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { afterWakeWord, isMuteCommand, isUnmuteCommand } from "../lib/voiceCommands";
import { pickVoice, speechChunks, textForSpeech, useVoice, VoiceProvider } from "./voice";

describe("voice phrases", () => {
  it.each(["mute", "Mute ho jao", "chup ho jao", "AURA mute", "mat suno", "stop listening"])(
    "'%s' mutes",
    (text) => expect(isMuteCommand(text)).toBe(true),
  );

  it.each(["awaz mute karo please and play next", "music band karo", "what is mute"])(
    "'%s' is not a mute command",
    (text) => expect(isMuteCommand(text)).toBe(false),
  );

  it.each(["unmute", "ab mujhe suno", "AURA suno", "hey aura", "suno"])("'%s' unmutes", (text) =>
    expect(isUnmuteCommand(text)).toBe(true),
  );

  it("does not treat a request that starts with hey AURA as unmute", () => {
    expect(isUnmuteCommand("hey aura what time is it")).toBe(false);
  });

  it("strips the wake word", () => {
    expect(afterWakeWord("AURA, awaz kam karo")).toBe("awaz kam karo");
    expect(afterWakeWord("hey aura next song")).toBe("next song");
    expect(afterWakeWord("aura")).toBe("");
    expect(afterWakeWord("tum hi ho, ab tum hi ho")).toBeNull();
  });
});

describe("speech text", () => {
  it("removes markdown, links and emoji", () => {
    expect(textForSpeech("Chala diya ▶️ **Pasoori** https://youtu.be/x")).toBe("Chala diya Pasoori");
    expect(textForSpeech("1. **One**\n2. Two")).toBe("One Two");
  });

  it("splits long text into sentence chunks", () => {
    const text = "Pehla jumla hai. ".repeat(30);
    const chunks = speechChunks(text, 100);
    expect(chunks.length).toBeGreaterThan(3);
    expect(chunks.every((c) => c.length <= 100)).toBe(true);
  });

  it("prefers natural voices for the language", () => {
    const voice = (name: string, lang: string) => ({ name, lang }) as SpeechSynthesisVoice;
    const voices = [
      voice("Microsoft Ravi - English (India)", "en-IN"),
      voice("Microsoft Neerja Online (Natural) - English (India)", "en-IN"),
      voice("Microsoft Ava Online (Natural) - English (United States)", "en-US"),
    ];
    expect(pickVoice(voices, "en-IN", "")?.name).toContain("Neerja");
    expect(pickVoice(voices, "en-US", "")?.name).toContain("Ava");
    expect(pickVoice(voices, "en-IN", "Microsoft Ravi - English (India)")?.name).toContain("Ravi");
  });
});

// ---------- hands-free session with a fake microphone ----------

class FakeRecognition extends EventTarget implements SpeechRecognitionLike {
  static instances: FakeRecognition[] = [];
  lang = "";
  continuous = false;
  interimResults = false;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null = null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null = null;
  onend: (() => void) | null = null;
  running = false;

  constructor() {
    super();
    FakeRecognition.instances.push(this);
  }
  start() {
    this.running = true;
  }
  stop() {
    this.running = false;
    this.onend?.();
  }
  abort() {
    this.stop();
  }
  /** Simulate the user finishing a sentence. */
  hear(text: string) {
    const result = Object.assign([{ transcript: text }], { isFinal: true });
    this.onresult?.({ resultIndex: 0, results: Object.assign([result], {}) } as unknown as SpeechRecognitionEventLike);
  }
}

const current = () => FakeRecognition.instances.filter((r) => r.running).at(-1)!;

function Probe({ heard }: { heard: string[] }) {
  const voice = useVoice();
  voice.setUtteranceHandler((text) => heard.push(text));
  return (
    <div>
      <span data-testid="mode">{voice.mode}</span>
      <button onClick={voice.startHandsFree}>start</button>
    </div>
  );
}

describe("hands-free listening", () => {
  beforeEach(() => {
    localStorage.clear();
    FakeRecognition.instances = [];
    window.webkitSpeechRecognition = FakeRecognition;
  });
  afterEach(() => {
    delete window.webkitSpeechRecognition;
  });

  it("keeps listening, mutes and unmutes by voice", () => {
    const heard: string[] = [];
    render(
      <VoiceProvider>
        <Probe heard={heard} />
      </VoiceProvider>,
    );
    act(() => screen.getByText("start").click());
    expect(screen.getByTestId("mode")).toHaveTextContent("listening");
    expect(current().continuous).toBe(true);
    expect(current().lang).toBe("en-IN");

    act(() => current().hear("youtube pe naat search karo"));
    expect(heard).toEqual(["youtube pe naat search karo"]);

    act(() => current().hear("mute"));
    expect(screen.getByTestId("mode")).toHaveTextContent("muted");
    act(() => current().hear("awaz kam karo"));
    expect(heard).toHaveLength(1); // ignored while muted

    act(() => current().hear("AURA suno"));
    expect(screen.getByTestId("mode")).toHaveTextContent("listening");
    act(() => current().hear("AURA, awaz kam karo"));
    expect(heard).toEqual(["youtube pe naat search karo", "awaz kam karo"]);
  });

  it("restarts the recognizer when the browser ends a session", async () => {
    render(
      <VoiceProvider>
        <Probe heard={[]} />
      </VoiceProvider>,
    );
    act(() => screen.getByText("start").click());
    const first = current();
    act(() => first.onend?.());
    await act(() => new Promise((resolve) => setTimeout(resolve, 300)));
    expect(FakeRecognition.instances.length).toBe(2);
    expect(current()).not.toBe(first);
  });

  it("remembers hands-free across restarts", () => {
    localStorage.setItem("aura.voice", JSON.stringify({ handsFree: true }));
    render(
      <VoiceProvider>
        <Probe heard={[]} />
      </VoiceProvider>,
    );
    expect(screen.getByTestId("mode")).toHaveTextContent("listening");
  });
});
