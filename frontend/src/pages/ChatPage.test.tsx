import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { aiReady, mockApi, sseResponse } from "../test/mockApi";
import { VoiceProvider } from "../hooks/voice";
import { ChatPage } from "./ChatPage";

const renderPage = (ui: React.ReactElement) => render(<VoiceProvider>{ui}</VoiceProvider>);

const userMessage = {
  id: 1,
  role: "user",
  content: "Help me plan tomorrow",
  status: "complete",
  model: null,
  created_at: "2026-12-12T08:00:00Z",
};

const assistantMessage = {
  id: 2,
  role: "assistant",
  content: "Sure! **What time** do you want to start?",
  status: "complete",
  model: "qwen3:1.7b",
  created_at: "2026-12-12T08:00:05Z",
};

describe("ChatPage", () => {
  it("sends a message and shows the streamed reply", async () => {
    const fetchSpy = mockApi({
      "/api/chat/conversations": () => Response.json([]),
      "POST /api/chat/conversations": () =>
        Response.json({ id: 7, title: "New conversation", created_at: "", updated_at: "" }, { status: 201 }),
      "POST /api/chat/conversations/7/messages": () =>
        sseResponse([
          ["user_message", { message: userMessage, conversation_title: "Help me plan tomorrow" }],
          ["token", { text: "Sure! **What time**" }],
          ["token", { text: " do you want to start?" }],
          ["done", { message: assistantMessage }],
        ]),
    });

    renderPage(<ChatPage aiStatus={aiReady} />);
    await userEvent.type(screen.getByLabelText("Message Alexa"), "Help me plan tomorrow{Enter}");

    expect(await screen.findByText("What time")).toBeInTheDocument();
    expect(screen.getByText("Help me plan tomorrow", { selector: ".bubble" })).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByText("Help me plan tomorrow", { selector: ".chat-title" })).toBeInTheDocument(),
    );
    expect(screen.getByLabelText("Message Alexa")).toHaveValue("");

    const sendCall = fetchSpy.mock.calls.find(([url]) => url === "/api/chat/conversations/7/messages");
    expect(JSON.parse(sendCall![1]!.body as string)).toEqual({ content: "Help me plan tomorrow" });
  });

  it("shows the error when the model fails", async () => {
    mockApi({
      "/api/chat/conversations": () => Response.json([]),
      "POST /api/chat/conversations": () =>
        Response.json({ id: 8, title: "New conversation", created_at: "", updated_at: "" }, { status: 201 }),
      "POST /api/chat/conversations/8/messages": () =>
        sseResponse([
          ["user_message", { message: userMessage, conversation_title: "Help me plan tomorrow" }],
          ["error", { error: "Can't reach Ollama. Make sure the Ollama app is running.", message: null }],
        ]),
    });

    renderPage(<ChatPage aiStatus={aiReady} />);
    await userEvent.click(screen.getByRole("button", { name: "Aaj kya karna hai?" }));

    expect(await screen.findByText(/Can't reach Ollama/)).toBeInTheDocument();
  });

  it("disables the composer and explains when the model is offline", () => {
    mockApi({ "/api/chat/conversations": () => Response.json([]) });

    renderPage(<ChatPage aiStatus={{ ...aiReady, available: false, error: "Ollama is not reachable" }} />);

    expect(screen.getByRole("alert")).toHaveTextContent("Make sure the Ollama app is running");
    expect(screen.getByLabelText("Message Alexa")).toBeDisabled();
  });

  it("opens a past conversation from history", async () => {
    mockApi({
      "/api/chat/conversations": () =>
        Response.json([{ id: 3, title: "Study plan", created_at: "", updated_at: "2026-12-12T08:00:00Z" }]),
      "/api/chat/conversations/3": () =>
        Response.json({
          id: 3,
          title: "Study plan",
          created_at: "",
          updated_at: "",
          messages: [userMessage, assistantMessage],
        }),
    });

    renderPage(<ChatPage aiStatus={aiReady} />);
    await userEvent.click(screen.getByRole("button", { name: /History/ }));
    await userEvent.click(await screen.findByText("Study plan", { selector: ".drawer-title" }));

    expect(await screen.findByText("What time")).toBeInTheDocument();
  });
});
