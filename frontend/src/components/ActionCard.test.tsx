import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Action } from "../api/actions";
import { mockApi } from "../test/mockApi";
import { ActionCard } from "./ActionCard";

const taskAction: Action = {
  id: 5,
  kind: "create_task",
  summary: "Add task “Gym” on Sat 13 Dec, 7:00 AM",
  payload: { title: "Gym", scheduled_at: "2026-12-13T02:00:00Z", recurrence: "none", duration_minutes: null },
  risk: "low",
  status: "awaiting",
  result: null,
  verified: null,
  verification_note: null,
  error: null,
  created_at: "2026-12-12T08:00:00Z",
  decided_at: null,
  completed_at: null,
};

describe("ActionCard", () => {
  it("does nothing until approved, then sends the edited task", async () => {
    const fetchSpy = mockApi({
      "POST /api/actions/5/approve": () =>
        Response.json({ ...taskAction, status: "done", verified: true, verification_note: "Saved, reminder set" }),
    });
    const onChange = vi.fn();

    render(<ActionCard action={taskAction} onChange={onChange} />);
    expect(fetchSpy).not.toHaveBeenCalled();

    const title = screen.getByLabelText("Task");
    await userEvent.clear(title);
    await userEvent.type(title, "Gym session");
    await userEvent.click(screen.getByRole("button", { name: "Haan, kar do" }));

    const call = fetchSpy.mock.calls.find(([url]) => url === "/api/actions/5/approve");
    const body = JSON.parse(call![1]!.body as string);
    expect(body.edits.title).toBe("Gym session");
    expect(body.edits.recurrence).toBe("none");
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ status: "done" }));
  });

  it("rejects without executing", async () => {
    const fetchSpy = mockApi({
      "POST /api/actions/5/reject": () => Response.json({ ...taskAction, status: "rejected" }),
    });
    const onChange = vi.fn();

    render(<ActionCard action={taskAction} onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "Nahi" }));

    expect(fetchSpy.mock.calls.map(([url]) => url)).toEqual(["/api/actions/5/reject"]);
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ status: "rejected" }));
  });

  it("shows the verified outcome", () => {
    render(
      <ActionCard
        action={{ ...taskAction, status: "done", verified: true, verification_note: "Reminder set" }}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByText(/verified/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Haan, kar do" })).not.toBeInTheDocument();
  });
});
