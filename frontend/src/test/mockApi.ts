import { vi } from "vitest";

type Handler = (init?: RequestInit) => Response | Promise<Response>;

/**
 * Route fetch() calls by "METHOD /path" (or just "/path" for GET) to handlers.
 * Unknown routes return 404.
 */
export function mockApi(routes: Record<string, Handler>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = init?.method ?? "GET";
    const handler = routes[`${method} ${url}`] ?? (method === "GET" ? routes[url] : undefined);
    if (!handler) return Response.json({ detail: "Not Found" }, { status: 404 });
    return handler(init);
  });
}

/** A text/event-stream response that delivers the given events in separate chunks. */
export function sseResponse(events: Array<[string, unknown]>): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const [event, data] of events) {
        controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
      }
      controller.close();
    },
  });
  return new Response(stream, { headers: { "Content-Type": "text/event-stream" } });
}

export const healthyResponse = {
  status: "ok",
  app: "AURA AI",
  version: "0.1.0",
  environment: "test",
  database: "ok",
  timezone: "Asia/Karachi",
  server_time: "2026-12-12T08:00:00Z",
};

export const aiReady = {
  provider: "ollama",
  model: "qwen3:1.7b",
  available: true,
  model_installed: true,
  installed_models: ["qwen3:1.7b"],
  error: null,
};
