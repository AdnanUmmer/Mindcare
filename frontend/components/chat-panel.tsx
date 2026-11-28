"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import { formatTime } from "@/lib/format";
import type { ChatMessage } from "@/lib/types";
import { useSubmit } from "@/lib/use-submit";

import { Button, Notice } from "./ui";

/** Add messages without duplicates, in time order. Exported for tests. */
export function mergeMessages(current: ChatMessage[], incoming: ChatMessage[]): ChatMessage[] {
  const byId = new Map(current.map((m) => [m.id, m]));
  for (const m of incoming) byId.set(m.id, m);
  return [...byId.values()].sort((a, b) => a.created_at.localeCompare(b.created_at));
}

export function socketUrl(bookingId: string, location: Pick<Location, "protocol" | "host">) {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${location.host}/api/v1/ws/sessions/${bookingId}/`;
}

export function ChatPanel({
  bookingId,
  role,
  canSend,
}: {
  bookingId: string;
  role: "client" | "doctor";
  canSend: boolean;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [live, setLive] = useState(false);
  const { busy, error, run } = useSubmit();
  const bottom = useRef<HTMLLIElement>(null);

  useEffect(() => {
    void api<ChatMessage[]>(`/sessions/${bookingId}/messages/`).then((m) =>
      setMessages((cur) => mergeMessages(cur, m)),
    );
    if (!canSend) return;
    const ws = new WebSocket(socketUrl(bookingId, window.location));
    ws.onopen = () => setLive(true);
    ws.onclose = () => setLive(false);
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data as string) as { type: string; message: ChatMessage };
      if (data.type === "message") setMessages((cur) => mergeMessages(cur, [data.message]));
    };
    return () => ws.close();
  }, [bookingId, canSend]);

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "nearest" });
  }, [messages.length]);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const body = draft.trim();
    if (!body) return;
    const sent = await run(() =>
      api<ChatMessage>(`/sessions/${bookingId}/messages/`, { method: "POST", body: { body } }),
    );
    if (sent) {
      setDraft("");
      setMessages((cur) => mergeMessages(cur, [sent]));
    }
  }

  return (
    <section aria-labelledby="chat-heading" className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 id="chat-heading" className="text-lg font-semibold text-navy-900">
          Chat
        </h2>
        {canSend && (
          <span className="text-xs text-navy-600">{live ? "Connected" : "Connecting…"}</span>
        )}
      </div>
      <ol
        aria-live="polite"
        className="max-h-96 space-y-2 overflow-y-auto rounded-2xl border border-line bg-white p-4"
      >
        {messages.length === 0 && <li className="text-sm text-navy-600">No messages yet.</li>}
        {messages.map((m) => {
          const mine = m.sender === role;
          return (
            <li key={m.id} className={`flex ${mine ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[80%] rounded-2xl px-4 py-2 text-sm ${
                  mine ? "bg-teal-700 text-white" : "bg-offwhite text-navy-800"
                }`}
              >
                <p className="sr-only">
                  {mine ? "You" : m.sender === "doctor" ? "Doctor" : "Client"}:
                </p>
                <p className="whitespace-pre-wrap">{m.body}</p>
                <p className={`mt-1 text-xs ${mine ? "text-teal-100" : "text-navy-600"}`}>
                  {formatTime(m.created_at)}
                </p>
              </div>
            </li>
          );
        })}
        <li ref={bottom} aria-hidden />
      </ol>
      {error && <Notice tone="error">{error}</Notice>}
      {canSend ? (
        <form onSubmit={send} className="flex gap-2">
          <label htmlFor="chat-input" className="sr-only">
            Message
          </label>
          <textarea
            id="chat-input"
            rows={2}
            maxLength={4000}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
            className="flex-1 rounded-xl border border-line bg-white px-3 py-2 text-base"
          />
          <Button type="submit" busy={busy}>
            Send
          </Button>
        </form>
      ) : (
        <p className="text-sm text-navy-600">Messages can be sent during the session.</p>
      )}
    </section>
  );
}
