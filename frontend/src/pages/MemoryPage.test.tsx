import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Memory } from "../api/memories";
import { mockApi } from "../test/mockApi";
import { MemoryPage } from "./MemoryPage";

const memory = (id: number, content: string, extra: Partial<Memory> = {}): Memory => ({
  id,
  content,
  category: "other",
  sensitive: false,
  source: "chat",
  created_at: "2026-12-12T08:00:00Z",
  updated_at: "2026-12-12T08:00:00Z",
  ...extra,
});

describe("MemoryPage", () => {
  it("lists memories with a lock on sensitive ones", async () => {
    mockApi({
      "/api/memories": () =>
        Response.json([memory(1, "Mujhe chai pasand hai"), memory(2, "Bank PIN 1234", { sensitive: true })]),
    });
    render(<MemoryPage />);

    expect(await screen.findByText("Mujhe chai pasand hai")).toBeInTheDocument();
    expect(screen.getByTitle("Sensitive: never sent to any AI")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Export" })).toHaveAttribute("href", "/api/memories/export");
  });

  it("adds a memory and searches", async () => {
    const items: Memory[] = [];
    const fetchSpy = mockApi({
      "/api/memories": () => Response.json(items),
      "/api/memories?q=chai": () => Response.json(items.filter((m) => m.content.includes("chai"))),
      "POST /api/memories": (init) => {
        const body = JSON.parse(String(init!.body));
        const saved = memory(items.length + 1, body.content, { category: body.category });
        items.push(saved);
        return Response.json(saved, { status: 201 });
      },
    });
    render(<MemoryPage />);
    expect(await screen.findByText("Alexa doesn't remember anything yet.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("New memory"), { target: { value: "Mujhe chai pasand hai" } });
    fireEvent.change(screen.getByLabelText("New memory category"), { target: { value: "preference" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Mujhe chai pasand hai")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Search memories"), { target: { value: "chai" } });
    await waitFor(() => expect(fetchSpy).toHaveBeenCalledWith("/api/memories?q=chai", expect.any(Object)));
  });

  it("deletes after confirmation", async () => {
    let items = [memory(1, "Old fact")];
    mockApi({
      "/api/memories": () => Response.json(items),
      "DELETE /api/memories/1": () => {
        items = [];
        return new Response(null, { status: 204 });
      },
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<MemoryPage />);

    fireEvent.click(await screen.findByRole("button", { name: 'Delete memory "Old fact"' }));
    await waitFor(() => expect(screen.queryByText("Old fact")).not.toBeInTheDocument());
  });
});
