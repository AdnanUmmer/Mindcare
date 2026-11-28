"use client";

import { useEffect, useState } from "react";

import { type PublicReview, monthLabel } from "@/components/doctor-reviews";
import { RequireRole } from "@/components/guard";
import { Stars } from "@/components/review-form";
import { Loading, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";

export function MyReviews() {
  return <RequireRole roles={["doctor"]}>{() => <Inner />}</RequireRole>;
}

function Inner() {
  const [items, setItems] = useState<PublicReview[] | null>(null);
  useEffect(() => {
    void api<PublicReview[]>("/doctor/reviews/").then(setItems);
  }, []);
  if (!items) return <Loading />;
  return (
    <div className="space-y-6">
      <PageTitle
        title="Your reviews"
        intro="What clients see on your profile. Reviewers are shown as “Verified client”."
      />
      {items.length === 0 ? (
        <p className="text-navy-600">No reviews yet.</p>
      ) : (
        <ul className="space-y-3">
          {items.map((r, i) => (
            <li key={i} className="rounded-2xl border border-line bg-white p-4 text-sm">
              <Stars rating={r.rating} />
              {r.text && <p className="mt-1 whitespace-pre-line text-navy-800">{r.text}</p>}
              <p className="mt-1 text-xs text-navy-600">
                {r.author} · {monthLabel(r.month)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
