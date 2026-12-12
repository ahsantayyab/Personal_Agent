import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import { aiReady, healthyResponse, mockApi } from "./test/mockApi";

const baseRoutes = {
  "/api/health": () => Response.json(healthyResponse),
  "/api/ai/status": () => Response.json(aiReady),
  "/api/chat/conversations": () => Response.json([]),
  "/api/notifications?unread_only=true": () => Response.json([]),
};

describe("App", () => {
  it("shows the backend as online when /api/health succeeds", async () => {
    const fetchSpy = mockApi(baseRoutes);

    render(<App />);

    expect((await screen.findAllByText("Online")).length).toBeGreaterThan(0);
    expect(fetchSpy).toHaveBeenCalledWith("/api/health", expect.any(Object));
  });

  it("shows the backend as offline when the server is unreachable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));

    render(<App />);

    expect(await screen.findByText("Offline")).toBeInTheDocument();
  });

  it("renders all navigation sections", async () => {
    mockApi(baseRoutes);
    render(<App />);

    await screen.findByRole("link", { name: "Chat" });
    for (const label of ["Chat", "Calendar", "Tasks", "Memory", "Settings"]) {
      expect(screen.getByRole("link", { name: label })).toBeInTheDocument();
    }
  });

  it("navigates to Settings and shows server and AI details", async () => {
    mockApi(baseRoutes);
    render(<App />);

    act(() => {
      window.location.hash = "#/settings";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });

    await waitFor(() => expect(screen.getByText("Asia/Karachi")).toBeInTheDocument());
    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    expect(screen.getByText("Alexa SNA v0.1.0")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "AI model" })).toBeInTheDocument();
    expect(screen.getAllByText("qwen3:1.7b").length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "Voice" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Run 24/7" })).toBeInTheDocument();
  });

  it("asks for a password on first run and opens after setup", async () => {
    let status = { setup_required: true, authenticated: false };
    const fetchSpy = mockApi({
      ...baseRoutes,
      "/api/auth/status": () => Response.json(status),
      "POST /api/auth/setup": () => {
        status = { setup_required: false, authenticated: true };
        return Response.json(status);
      },
    });
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Welcome to Alexa" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Chat" })).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "short" } });
    fireEvent.change(screen.getByLabelText("Repeat password"), { target: { value: "short" } });
    fireEvent.click(screen.getByRole("button", { name: "Set password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("at least 8");

    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "long enough pass" } });
    fireEvent.change(screen.getByLabelText("Repeat password"), { target: { value: "long enough pass" } });
    fireEvent.click(screen.getByRole("button", { name: "Set password" }));

    expect(await screen.findByRole("link", { name: "Chat" })).toBeInTheDocument();
    const setupCall = fetchSpy.mock.calls.find(([url]) => url === "/api/auth/setup");
    expect(JSON.parse(String(setupCall![1]!.body))).toEqual({ password: "long enough pass" });
  });

  it("shows the login screen with the server's error for a wrong password", async () => {
    mockApi({
      ...baseRoutes,
      "/api/auth/status": () => Response.json({ setup_required: false, authenticated: false }),
      "POST /api/auth/login": () => Response.json({ detail: "Wrong password." }, { status: 401 }),
    });
    render(<App />);

    fireEvent.change(await screen.findByLabelText("Password"), { target: { value: "guess" } });
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong password.");
  });

  it("returns to the login screen when the session expires", async () => {
    let authenticated = true;
    mockApi({
      ...baseRoutes,
      "/api/auth/status": () => Response.json({ setup_required: false, authenticated }),
      "/api/chat/conversations": () =>
        authenticated ? Response.json([]) : Response.json({ detail: "Login required" }, { status: 401 }),
    });
    render(<App />);
    await screen.findByRole("link", { name: "Chat" });

    authenticated = false;
    const { apiGet } = await import("./api/client");
    await apiGet("/chat/conversations").catch(() => undefined);

    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });
});
