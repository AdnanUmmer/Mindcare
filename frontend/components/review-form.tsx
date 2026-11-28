"use client";

import { useState } from "react";

import { api } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

import { Button, Card, Field, Notice } from "./ui";

export interface OwnReview {
  rating: number;
  text: string;
  hidden: boolean;
  created_at: string;
}

export function Stars({ rating, label }: { rating: number; label?: string }) {
  return (
    <span aria-label={label ?? `${rating} out of 5`} className="text-teal-700">
      {"★".repeat(rating)}
      <span className="text-line">{"★".repeat(5 - rating)}</span>
    </span>
  );
}

/** Leave a review for a completed session. Shown as "Verified client"; never edited. */
export function ReviewForm({
  bookingId,
  existing,
  canReview,
  onSaved,
}: {
  bookingId: string;
  existing: OwnReview | null;
  canReview: boolean;
  onSaved: (r: OwnReview) => void;
}) {
  const [rating, setRating] = useState(0);
  const [text, setText] = useState("");
  const { busy, error, fields, run } = useSubmit();

  if (existing) {
    return (
      <Card className="space-y-2">
        <h2 className="text-lg font-semibold text-navy-900">Your review</h2>
        <Stars rating={existing.rating} />
        {existing.text && <p className="whitespace-pre-line text-navy-800">{existing.text}</p>}
        {existing.hidden && <Notice>Our team has hidden this review from other clients.</Notice>}
      </Card>
    );
  }
  if (!canReview) return null;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const saved = await run(() =>
      api<OwnReview>(`/client/bookings/${bookingId}/review/`, {
        method: "POST",
        body: { rating, text },
      }),
    );
    if (saved) onSaved(saved);
  }

  return (
    <Card>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <div>
          <h2 className="text-lg font-semibold text-navy-900">How was your session?</h2>
          <p className="text-sm text-navy-600">
            Other clients see your review as &quot;Verified client&quot;, never your name. Please
            don&apos;t include names or details about your health. You can&apos;t change a review
            once it&apos;s posted.
          </p>
        </div>
        {error && <Notice tone="error">{error}</Notice>}
        <fieldset>
          <legend className="text-sm font-semibold text-navy-800">Rating</legend>
          <div className="mt-1 flex gap-1">
            {[1, 2, 3, 4, 5].map((n) => (
              <label key={n} className="cursor-pointer text-2xl">
                <input
                  type="radio"
                  name="rating"
                  value={n}
                  checked={rating === n}
                  onChange={() => setRating(n)}
                  className="sr-only"
                />
                <span aria-hidden className={n <= rating ? "text-teal-700" : "text-line"}>
                  ★
                </span>
                <span className="sr-only">
                  {n} star{n > 1 ? "s" : ""}
                </span>
              </label>
            ))}
          </div>
          {fields.rating && <p className="text-sm text-error-700">{fields.rating.join(" ")}</p>}
        </fieldset>
        <Field label="A few words (optional)" errors={fields.text}>
          {(p) => (
            <textarea
              {...p}
              rows={3}
              maxLength={1000}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          )}
        </Field>
        <Button type="submit" busy={busy} disabled={rating === 0}>
          Post review
        </Button>
      </form>
    </Card>
  );
}
