"use client";

import { useCallback, useState } from "react";

import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { ClinicalNote } from "@/lib/types";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

import { Button, Card, Field, Notice } from "./ui";

/** The doctor's private notes about this client. Only the writing doctor ever sees them. */
export function NotesPanel({ bookingId }: { bookingId: string }) {
  const fetcher = useCallback(
    () => api<ClinicalNote[]>(`/doctor/bookings/${bookingId}/notes/`),
    [bookingId],
  );
  const {
    data: notes,
    error: loadError,
    reload: load,
  } = useLoad(fetcher, "We couldn't load your notes.");
  const [draft, setDraft] = useState("");
  const [amending, setAmending] = useState<ClinicalNote | null>(null);
  const { busy, error, fields, run } = useSubmit();

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const url = amending
      ? `/doctor/notes/${amending.id}/amend/`
      : `/doctor/bookings/${bookingId}/notes/`;
    const ok = await run(() => api(url, { method: "POST", body: { body: draft } }));
    if (ok !== undefined) {
      setDraft("");
      setAmending(null);
      await load();
    }
  }

  return (
    <Card className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-navy-900">Your private notes</h2>
        <p className="text-sm text-navy-600">
          Only you can read these. They&apos;re encrypted, and MindCare staff can&apos;t open them.
          Notes can&apos;t be edited or deleted; add a correction instead.
        </p>
      </div>
      {loadError && <Notice tone="error">{loadError}</Notice>}
      {notes === null ? (
        loadError ? null : (
          <p className="text-sm text-navy-600">Loading…</p>
        )
      ) : notes.length === 0 ? (
        <p className="text-sm text-navy-600">No notes about this client yet.</p>
      ) : (
        <ol className="space-y-3">
          {notes.map((n) => (
            <li key={n.id} className="rounded-xl bg-offwhite p-3 text-sm">
              <p className="text-xs text-navy-600">
                {formatDateTime(n.created_at)}
                {n.amends && " · correction"}
              </p>
              <p className="mt-1 whitespace-pre-wrap text-navy-800">{n.body}</p>
              <Button
                variant="quiet"
                className="mt-1 px-0 py-1"
                onClick={() => {
                  setAmending(n);
                  setDraft(n.body);
                }}
              >
                Add a correction
              </Button>
            </li>
          ))}
        </ol>
      )}
      <form onSubmit={save} className="space-y-3" noValidate>
        {error && <Notice tone="error">{error}</Notice>}
        <Field
          label={amending ? "Correction (the original is kept)" : "New note"}
          errors={fields.body}
        >
          {(p) => (
            <textarea
              {...p}
              rows={5}
              maxLength={20000}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
            />
          )}
        </Field>
        <div className="flex gap-3">
          <Button type="submit" busy={busy} disabled={!draft.trim()}>
            {amending ? "Save correction" : "Save note"}
          </Button>
          {amending && (
            <Button
              variant="quiet"
              onClick={() => {
                setAmending(null);
                setDraft("");
              }}
            >
              Cancel
            </Button>
          )}
        </div>
      </form>
    </Card>
  );
}
