"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

import { Stars } from "./review-form";
import { Card } from "./ui";

export interface PublicReview {
  author: string;
  rating: number;
  text: string;
  month: string;
}

export function monthLabel(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric" }).format(
    new Date(Date.UTC(y!, (m ?? 1) - 1, 15)),
  );
}

export function DoctorReviews({ doctorId }: { doctorId: string }) {
  const [data, setData] = useState<{
    rating_average: number | null;
    review_count: number;
    results: PublicReview[];
  } | null>(null);

  useEffect(() => {
    void api<typeof data>(`/doctors/${doctorId}/reviews/`).then(setData);
  }, [doctorId]);

  if (!data) return null;
  return (
    <Card className="space-y-4">
      <h2 className="text-lg font-semibold text-navy-900">
        Reviews
        {data.rating_average !== null && (
          <span className="ml-2 text-base font-normal text-navy-600">
            {data.rating_average} out of 5 from {data.review_count}{" "}
            {data.review_count === 1 ? "client" : "clients"}
          </span>
        )}
      </h2>
      {data.results.length === 0 ? (
        <p className="text-sm text-navy-600">No reviews yet.</p>
      ) : (
        <ul className="space-y-3">
          {data.results.map((r, i) => (
            <li key={i} className="rounded-xl bg-offwhite p-3 text-sm">
              <Stars rating={r.rating} />
              {r.text && <p className="mt-1 whitespace-pre-line text-navy-800">{r.text}</p>}
              <p className="mt-1 text-xs text-navy-600">
                {r.author} · {monthLabel(r.month)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
