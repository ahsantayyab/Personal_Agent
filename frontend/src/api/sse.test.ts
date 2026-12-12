import { describe, expect, it } from "vitest";
import { SseParser } from "./sse";

describe("SseParser", () => {
  it("parses complete events", () => {
    const parser = new SseParser();
    expect(parser.push('event: token\ndata: {"text":"Hi"}\n\n')).toEqual([
      { event: "token", data: '{"text":"Hi"}' },
    ]);
  });

  it("buffers events split across chunks", () => {
    const parser = new SseParser();
    expect(parser.push("event: tok")).toEqual([]);
    expect(parser.push('en\ndata: {"text":')).toEqual([]);
    expect(parser.push('"a"}\n\nevent: done\ndata: {}\n\n')).toEqual([
      { event: "token", data: '{"text":"a"}' },
      { event: "done", data: "{}" },
    ]);
  });

  it("handles CRLF line endings and multi-line data", () => {
    const parser = new SseParser();
    expect(parser.push("data: line1\r\ndata: line2\r\n\r\n")).toEqual([
      { event: "message", data: "line1\nline2" },
    ]);
  });
});
