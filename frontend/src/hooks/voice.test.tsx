import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { afterWakeWord, isMusicControl, isMuteCommand, isUnmuteCommand } from "../lib/voiceCommands";
import { VoiceBar } from "../components/VoiceBar";
import { ECHO_TAIL_MS, isEcho, pickVoice, RECOGNITION_STALL_MS, speechChunks, textForSpeech, useVoice, VoiceProvider } from "./voice";

describe("voice phrases", () => {
  it.each(["mute", "Mute ho jao", "chup ho jao", "Alexa mute", "mat suno", "stop listening"])(
    "'%s' mutes",
    (text) => expect(isMuteCommand(text)).toBe(true),
  );

  it.each(["awaz mute karo please and play next", "music band karo", "what is mute"])(
    "'%s' is not a mute command",
    (text) => expect(isMuteCommand(text)).toBe(false),
  );

  it.each(["unmute", "ab mujhe suno", "Alexa suno", "hey alexa", "suno"])("'%s' unmutes", (text) =>
    expect(isUnmuteCommand(text)).toBe(true),
  );

  it.each(["pause karo", "gaana band karo", "agla gaana", "awaz kam karo", "volume 40 kar do"])(
    "'%s' is a music control",
    (text) => expect(isMusicControl(text)).toBe(true),
  );

  it.each(["tum hi ho ab tum hi ho", "dil dil pakistan jaan jaan pakistan", "ruko na jao abhi mere paas baitho yahan"])(
    "lyrics '%s' are not a music control",
    (text) => expect(isMusicControl(text)).toBe(false),
  );

  it("does not treat a request that starts with hey Alexa as unmute", () => {
    expect(isUnmuteCommand("hey alexa what time is it")).toBe(false);
  });

  it("strips the wake word", () => {
    expect(afterWakeWord("Alexa, awaz kam karo")).toBe("awaz kam karo");
    expect(afterWakeWord("hey alexa next song")).toBe("next song");
    expect(afterWakeWord("alexa")).toBe("");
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

function MusicProbe({ heard }: { heard: string[] }) {
  const voice = useVoice();
  voice.setUtteranceHandler((text) => heard.push(text));
  return (
    <div>
      <span data-testid="music">{voice.musicMode ? "on" : "off"}</span>
      <button onClick={voice.startHandsFree}>start</button>
      <button onClick={() => voice.setMusicMode(true, 60)}>music</button>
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

    act(() => current().hear("Alexa suno"));
    expect(screen.getByTestId("mode")).toHaveTextContent("listening");
    act(() => current().hear("Alexa, awaz kam karo"));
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

  it("restarts a recognizer that went silent without ending", () => {
    vi.useFakeTimers();
    try {
      render(
        <VoiceProvider>
          <Probe heard={[]} />
        </VoiceProvider>,
      );
      act(() => screen.getByText("start").click());
      const stalled = current();
      act(() => vi.advanceTimersByTime(RECOGNITION_STALL_MS + 6000));
      expect(stalled.running).toBe(false);
      expect(current()).not.toBe(stalled);
    } finally {
      vi.useRealTimers();
    }
  });

  it("music mode: lyrics ignored, short controls and 'Alexa …' work, ends when the song is over", () => {
    vi.useFakeTimers();
    try {
      const heard: string[] = [];
      render(
        <VoiceProvider>
          <MusicProbe heard={heard} />
        </VoiceProvider>,
      );
      act(() => screen.getByText("start").click());
      act(() => screen.getByText("music").click()); // a 60-second song
      act(() => current().hear("tum hi ho ab tum hi ho"));
      expect(heard).toEqual([]);
      act(() => current().hear("awaz kam karo"));
      act(() => current().hear("Alexa, kal ka plan banao"));
      expect(heard).toEqual(["awaz kam karo", "kal ka plan banao"]);
      expect(screen.getByTestId("music")).toHaveTextContent("on");

      act(() => vi.advanceTimersByTime(80_000)); // song over
      expect(screen.getByTestId("music")).toHaveTextContent("off");
      act(() => current().hear("aaj kya karna hai"));
      expect(heard.at(-1)).toBe("aaj kya karna hai");
    } finally {
      vi.useRealTimers();
    }
  });

  it("'pause karo' during a song ends music mode", () => {
    const heard: string[] = [];
    render(
      <VoiceProvider>
        <MusicProbe heard={heard} />
      </VoiceProvider>,
    );
    act(() => screen.getByText("start").click());
    act(() => screen.getByText("music").click());
    act(() => current().hear("pause karo"));
    expect(heard).toEqual(["pause karo"]);
    expect(screen.getByTestId("music")).toHaveTextContent("off");
  });

  it("keeps trying after a temporary mic error; a permission error shows a Suno button", async () => {
    render(
      <VoiceProvider>
        <Probe heard={[]} />
        <VoiceBar />
      </VoiceProvider>,
    );
    act(() => screen.getByText("start").click());
    const first = current();
    act(() => {
      first.onerror?.({ error: "audio-capture" } as SpeechRecognitionErrorEventLike);
      first.onend?.();
    });
    expect(screen.getByTestId("mode")).toHaveTextContent("listening");
    await act(() => new Promise((resolve) => setTimeout(resolve, 700)));
    expect(current()).not.toBe(first);

    act(() => current().onerror?.({ error: "not-allowed" } as SpeechRecognitionErrorEventLike));
    expect(screen.getByTestId("mode")).toHaveTextContent("off");
    expect(screen.getByRole("alert")).toHaveTextContent("Mic ki ijazat");
    act(() => screen.getByRole("button", { name: "🎤 Suno" }).click());
    expect(screen.getByTestId("mode")).toHaveTextContent("listening");
  });

  it("remembers hands-free across restarts", () => {
    localStorage.setItem("alexa.voice", JSON.stringify({ handsFree: true }));
    render(
      <VoiceProvider>
        <Probe heard={[]} />
      </VoiceProvider>,
    );
    expect(screen.getByTestId("mode")).toHaveTextContent("listening");
  });
});

// ---------- speaking: streaming sentences, echo and barge-in ----------

class FakeSynth {
  spoken: SpeechSynthesisUtterance[] = [];
  cancelled = 0;
  speak(u: SpeechSynthesisUtterance) {
    this.spoken.push(u);
  }
  cancel() {
    this.cancelled += 1;
  }
  voices: SpeechSynthesisVoice[] = [];
  getVoices() {
    return this.voices;
  }
}

class FakeUtterance {
  lang = "";
  rate = 1;
  pitch = 1;
  voice: unknown = null;
  onend: (() => void) | null = null;
  onerror: ((event?: { error: string }) => void) | null = null;
  onstart: (() => void) | null = null;
  constructor(public text: string) {}
}

function Speaker({ heard }: { heard: string[] }) {
  const voice = useVoice();
  voice.setUtteranceHandler((text) => heard.push(text));
  return (
    <div>
      <span data-testid="mode">{voice.mode}</span>
      <button onClick={voice.startHandsFree}>start</button>
      <button onClick={() => void voice.speak("Aaj mausam bohat acha hai. Dhoop niklegi aur hawa thandi hogi.")}>
        talk
      </button>
      <button
        onClick={() => {
          const stream = voice.beginSpeech();
          stream.push("Pehla jumla. Doos");
          (window as unknown as { stream: typeof stream }).stream = stream;
        }}
      >
        stream
      </button>
    </div>
  );
}

describe("speaking", () => {
  let synth: FakeSynth;
  beforeEach(() => {
    localStorage.clear();
    FakeRecognition.instances = [];
    window.webkitSpeechRecognition = FakeRecognition;
    synth = new FakeSynth();
    Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true });
    (globalThis as Record<string, unknown>).SpeechSynthesisUtterance = FakeUtterance;
  });
  afterEach(() => {
    delete window.webkitSpeechRecognition;
    Reflect.deleteProperty(window, "speechSynthesis");
  });

  it("recognizes her own voice as echo", () => {
    expect(isEcho("aaj mausam acha", "Aaj mausam bohat acha hai.")).toBe(true);
    expect(isEcho("awaz kam karo", "Aaj mausam bohat acha hai.")).toBe(false);
  });

  it("speaks a streamed reply sentence by sentence", () => {
    render(
      <VoiceProvider>
        <Speaker heard={[]} />
      </VoiceProvider>,
    );
    act(() => screen.getByText("stream").click());
    expect(synth.spoken.map((u) => u.text)).toEqual(["Pehla jumla."]);
    const stream = (window as unknown as { stream: { push: (t: string) => void; end: () => Promise<void> } }).stream;
    act(() => {
      stream.push("ra jumla.");
      void stream.end();
    });
    expect(synth.spoken.map((u) => u.text)).toEqual(["Pehla jumla.", "Doosra jumla."]);
  });

  it("stops talking when the user talks over her, but ignores her own echo", () => {
    const heard: string[] = [];
    render(
      <VoiceProvider>
        <Speaker heard={heard} />
      </VoiceProvider>,
    );
    act(() => screen.getByText("start").click());
    act(() => screen.getByText("talk").click());
    expect(screen.getByTestId("mode")).toHaveTextContent("speaking");

    act(() => current().hear("aaj mausam bohat acha hai")); // echo through the speakers
    expect(heard).toEqual([]);
    expect(screen.getByTestId("mode")).toHaveTextContent("speaking");

    const cancelsBefore = synth.cancelled;
    act(() => current().hear("bas karo awaz kam karo"));
    expect(synth.cancelled).toBeGreaterThan(cancelsBefore);
    expect(screen.getByTestId("mode")).toHaveTextContent("listening");
    expect(heard).toEqual(["bas karo awaz kam karo"]);
  });

  it("ignores her own words that the mic delivers just after she stopped talking", () => {
    const heard: string[] = [];
    render(
      <VoiceProvider>
        <Speaker heard={heard} />
      </VoiceProvider>,
    );
    act(() => screen.getByText("start").click());
    act(() => screen.getByText("talk").click());
    act(() => synth.spoken.forEach((u) => u.onend?.(new Event("end") as SpeechSynthesisEvent)));
    expect(screen.getByTestId("mode")).toHaveTextContent("listening");

    act(() => current().hear("Aaj mausam bohat acha hai dhoop niklegi")); // late echo
    expect(heard).toEqual([]);
    act(() => current().hear("youtube pe naat lagao")); // the user, right after
    expect(heard).toEqual(["youtube pe naat lagao"]);

    const now = Date.now();
    vi.spyOn(Date, "now").mockReturnValue(now + ECHO_TAIL_MS + 1000);
    act(() => current().hear("aaj mausam acha hai kya")); // much later: the user's own question
    expect(heard.at(-1)).toBe("aaj mausam acha hai kya");
    vi.restoreAllMocks();
  });

  describe("when the online voice fails", () => {
    const online = { name: "Microsoft Neerja Online (Natural) - English (India)", lang: "en-IN", localService: false };
    const local = { name: "Microsoft Heera - English (India)", lang: "en-IN", localService: true };

    beforeEach(() => {
      synth.voices = [online, local] as unknown as SpeechSynthesisVoice[];
    });

    it("says it again with Windows' own voice after an error", () => {
      render(
        <VoiceProvider>
          <Speaker heard={[]} />
        </VoiceProvider>,
      );
      act(() => screen.getByText("talk").click());
      const first = synth.spoken[0] as unknown as FakeUtterance;
      expect((first.voice as { name: string }).name).toContain("Neerja");
      act(() => first.onerror?.({ error: "network" }));
      const retried = synth.spoken.slice(-2) as unknown as FakeUtterance[];
      expect(retried.map((u) => (u.voice as { name: string }).name)).toEqual([local.name, local.name]);
      expect(retried[0].text).toBe(first.text);

      // The next reply uses the local voice straight away.
      act(() => screen.getByText("talk").click());
      expect(((synth.spoken.at(-1) as unknown as FakeUtterance).voice as { name: string }).name).toBe(local.name);
    });

    it("switches when the online voice never starts", () => {
      vi.useFakeTimers();
      try {
        render(
          <VoiceProvider>
            <Speaker heard={[]} />
          </VoiceProvider>,
        );
        act(() => screen.getByText("talk").click());
        const before = synth.spoken.length;
        act(() => vi.advanceTimersByTime(7000));
        expect(synth.spoken.length).toBeGreaterThan(before);
        expect(((synth.spoken.at(-1) as unknown as FakeUtterance).voice as { name: string }).name).toBe(local.name);
      } finally {
        vi.useRealTimers();
      }
    });

    it("keeps the online voice when it starts fine", () => {
      vi.useFakeTimers();
      try {
        render(
          <VoiceProvider>
            <Speaker heard={[]} />
          </VoiceProvider>,
        );
        act(() => screen.getByText("talk").click());
        act(() => (synth.spoken[0] as unknown as FakeUtterance).onstart?.());
        const before = synth.spoken.length;
        act(() => vi.advanceTimersByTime(7000));
        expect(synth.spoken.length).toBe(before);
      } finally {
        vi.useRealTimers();
      }
    });
  });
});
