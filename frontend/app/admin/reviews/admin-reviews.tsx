"use client";

import { useCallback, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Stars } from "@/components/review-form";
import { Button, Field, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

interface AdminReview {
  booking_id: string;
  doctor_id: string;
  doctor_name: string;
  rating: number;
  text: string;
  created_at: string;
  hidden: boolean;
  hidden_reason: string;
}

export function AdminReviews() {
  return <RequireRole roles={["admin"]}>{() => <Inner />}</RequireRole>;
}

function Inner() {
  const fetcher = useCallback(() => api<AdminReview[]>("/admin/reviews/"), []);
  const { data: items, error, reload: load } = useLoad(fetcher, "Couldn't load reviews.");

  if (error && !items) return <Notice tone="error">{error}</Notice>;
  if (!items) return <Loading />;
  return (
    <div className="space-y-6">
      <PageTitle
        title="Reviews"
        intro="Hide a review that names someone, shares health details or is abusive. You can't edit what a client wrote. Every hide is recorded in the audit log."
      />
      {items.length === 0 ? (
        <p className="text-navy-600">No reviews yet.</p>
      ) : (
        <ul className="space-y-3">
          {items.map((r) => (
            <Row key={r.booking_id} review={r} onChange={load} />
          ))}
        </ul>
      )}
    </div>
  );
}

function Row({ review, onChange }: { review: AdminReview; onChange: () => Promise<void> }) {
  const [hiding, setHiding] = useState(false);
  const [reason, setReason] = useState("");
  const { busy, error, run } = useSubmit();

  async function act(path: "hide" | "unhide", body?: unknown) {
    const ok = await run(() =>
      api(`/admin/reviews/${review.booking_id}/${path}/`, { method: "POST", body }),
    );
    if (ok !== undefined) {
      setHiding(false);
      setReason("");
      await onChange();
    }
  }

  return (
    <li className="space-y-2 rounded-2xl border border-line bg-white p-4">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <Stars rating={review.rating} />
        <span className="text-navy-800">for {review.doctor_name}</span>
        <span className="text-navy-600">{formatDate(review.created_at)}</span>
        {review.hidden && <StatusPill tone="warn">Hidden</StatusPill>}
      </div>
      {review.text && <p className="whitespace-pre-line text-navy-800">{review.text}</p>}
      {review.hidden && review.hidden_reason && (
        <p className="text-sm text-navy-600">Reason: {review.hidden_reason}</p>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      {review.hidden ? (
        <Button variant="quiet" busy={busy} onClick={() => act("unhide")}>
          Show again
        </Button>
      ) : hiding ? (
        <div className="space-y-2">
          <Field label="Why hide it?">
            {(p) => <input {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}
          </Field>
          <div className="flex gap-3">
            <Button
              variant="danger"
              busy={busy}
              disabled={!reason.trim()}
              onClick={() => act("hide", { reason })}
            >
              Hide review
            </Button>
            <Button variant="quiet" onClick={() => setHiding(false)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : (
        <Button variant="secondary" onClick={() => setHiding(true)}>
          Hide
        </Button>
      )}
    </li>
  );
}
