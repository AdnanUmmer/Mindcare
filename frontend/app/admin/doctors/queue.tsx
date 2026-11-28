"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { BODY_LABELS, PRACTITIONER_LABELS, STATUS_LABELS } from "@/lib/labels";
import type { AdminDoctorListItem, VerificationStatus } from "@/lib/types";

const TABS: { status: VerificationStatus | ""; label: string }[] = [
  { status: "submitted", label: "Waiting for review" },
  { status: "reupload_requested", label: "Changes requested" },
  { status: "approved", label: "Approved" },
  { status: "suspended", label: "Suspended" },
  { status: "rejected", label: "Rejected" },
  { status: "draft", label: "Not submitted" },
  { status: "", label: "All" },
];

export function Queue() {
  return <RequireRole roles={["admin"]}>{() => <QueueInner />}</RequireRole>;
}

function QueueInner() {
  const [status, setStatus] = useState<VerificationStatus | "">("submitted");
  const [doctors, setDoctors] = useState<AdminDoctorListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDoctors(null);
    setError(null);
    api<AdminDoctorListItem[]>(`/admin/doctors/${status ? `?status=${status}` : ""}`)
      .then(setDoctors)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load doctors."));
  }, [status]);

  return (
    <div className="space-y-6">
      <PageTitle
        title="Doctor verification"
        intro="Check each registration number against the official register and review the documents before approving."
      />
      <div role="tablist" aria-label="Filter by status" className="flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button
            key={t.label}
            role="tab"
            type="button"
            aria-selected={status === t.status}
            onClick={() => setStatus(t.status)}
            className={`rounded-full border px-4 py-1.5 text-sm ${
              status === t.status
                ? "border-teal-700 bg-teal-100 font-semibold text-navy-900"
                : "border-line bg-white text-navy-800"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {!doctors && !error && <Loading />}
      {doctors && doctors.length === 0 && <p className="text-navy-600">No doctors here.</p>}
      {doctors && doctors.length > 0 && (
        <div className="overflow-x-auto rounded-2xl border border-line bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line bg-offwhite text-navy-800">
              <tr>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Name
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Profession
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Registration
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Status
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Submitted
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {doctors.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-3">
                    <Link
                      href={`/admin/doctors/${d.id}`}
                      className="font-semibold text-teal-800 underline"
                    >
                      {d.full_name}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-navy-800">
                    {PRACTITIONER_LABELS[d.practitioner_type]}
                  </td>
                  <td className="px-4 py-3 text-navy-800">
                    {d.registration_body ? `${BODY_LABELS[d.registration_body]} ` : ""}
                    {d.registration_number || "None given"}
                  </td>
                  <td className="px-4 py-3">
                    <StatusPill>{STATUS_LABELS[d.verification_status]}</StatusPill>
                  </td>
                  <td className="px-4 py-3 text-navy-600">
                    {d.submitted_at ? formatDate(d.submitted_at) : "Not yet"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
