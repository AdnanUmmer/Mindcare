import { describe, expect, it } from "vitest";

import { gentleNotice } from "@/app/session/[id]/session-room";
import { mergeMessages, socketUrl } from "@/components/chat-panel";
import type { ChatMessage } from "@/lib/types";

const msg = (id: string, at: string): ChatMessage => ({
  id,
  sender: "client",
  body: id,
  created_at: at,
});

describe("chat", () => {
  it("merges history, sent and pushed messages without duplicates, in order", () => {
    const a = msg("a", "2030-01-01T10:00:00Z");
    const b = msg("b", "2030-01-01T10:01:00Z");
    const c = msg("c", "2030-01-01T10:02:00Z");
    // The sender gets their own message twice: from the POST response and the socket.
    expect(mergeMessages([a, c], [b, c]).map((m) => m.id)).toEqual(["a", "b", "c"]);
  });

  it("uses a same-origin socket, secure on https", () => {
    expect(socketUrl("abc", { protocol: "https:", host: "mindcare.example" })).toBe(
      "wss://mindcare.example/api/v1/ws/sessions/abc/",
    );
    expect(socketUrl("abc", { protocol: "http:", host: "127.0.0.1:3100" })).toBe(
      "ws://127.0.0.1:3100/api/v1/ws/sessions/abc/",
    );
  });
});

describe("end-of-session notice", () => {
  const end = "2030-01-01T10:50:00Z";
  const at = (iso: string) => new Date(iso).getTime();

  it("appears once, in the last 5 minutes, with no countdown number", () => {
    expect(gentleNotice(end, at("2030-01-01T10:40:00Z"))).toBeNull();
    const text = gentleNotice(end, at("2030-01-01T10:46:00Z"));
    expect(text).toMatch(/About 5 minutes left/);
    expect(gentleNotice(end, at("2030-01-01T10:49:30Z"))).toBe(text); // same words, no ticking
    expect(gentleNotice(end, at("2030-01-01T10:51:00Z"))).toBeNull();
  });
});
