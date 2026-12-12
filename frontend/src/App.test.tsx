import { act, render, screen, waitFor } from "@testing-library/react";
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

  it("renders all navigation sections", () => {
    mockApi(baseRoutes);
    render(<App />);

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
    expect(screen.getByText("AURA AI v0.1.0")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "AI model" })).toBeInTheDocument();
    expect(screen.getAllByText("qwen3:1.7b").length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "Voice" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Run 24/7" })).toBeInTheDocument();
  });
});
