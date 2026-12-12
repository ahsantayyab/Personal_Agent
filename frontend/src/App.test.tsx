import { act, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";

const healthyResponse = {
  status: "ok",
  app: "AURA AI",
  version: "0.1.0",
  environment: "test",
  database: "ok",
  timezone: "Asia/Karachi",
  server_time: "2026-12-12T08:00:00Z",
};

function mockFetch(impl: () => Promise<Response>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(impl);
}

describe("App", () => {
  it("shows the backend as online when /api/health succeeds", async () => {
    const fetchSpy = mockFetch(async () => Response.json(healthyResponse));

    render(<App />);

    expect(await screen.findByText("Online")).toBeInTheDocument();
    expect(fetchSpy).toHaveBeenCalledWith("/api/health", expect.any(Object));
  });

  it("shows the backend as offline when the server is unreachable", async () => {
    mockFetch(async () => {
      throw new TypeError("Failed to fetch");
    });

    render(<App />);

    expect(await screen.findByText("Offline")).toBeInTheDocument();
  });

  it("renders all navigation sections", () => {
    mockFetch(async () => Response.json(healthyResponse));
    render(<App />);

    for (const label of ["Chat", "Today", "Tasks", "Memory", "Settings"]) {
      expect(screen.getByRole("link", { name: label })).toBeInTheDocument();
    }
  });

  it("navigates to Settings and shows server details", async () => {
    mockFetch(async () => Response.json(healthyResponse));
    render(<App />);

    act(() => {
      window.location.hash = "#/settings";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });

    await waitFor(() => expect(screen.getByText("Asia/Karachi")).toBeInTheDocument());
    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    expect(screen.getByText("AURA AI v0.1.0")).toBeInTheDocument();
  });
});
