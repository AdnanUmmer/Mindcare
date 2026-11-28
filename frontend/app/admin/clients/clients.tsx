"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Card, Field, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, formatDateTime, rupees } from "@/lib/format";
import { BOOKING_STATUS_LABELS_NEUTRAL } from "@/lib/labels";
import type { AdminBooking } from "@/lib/types";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

interface AdminClient {
  id: string;
  full_name: string;
  display_name: string;
  email: string;
  phone: string;
  is_active: boolean;
  created_at: string;
}

interface AdminClientDetail extends AdminClient {
  consents: {
    consent_type: string;
    policy_version: string;
    granted_at: string;
    withdrawn_at: string | null;
  }[];
  bookings: AdminBooking[];
}

export function AdminClients() {
  return <RequireRole roles={["admin"]}>{() => <Inner />}</RequireRole>;
}

function Inner() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<AdminClient[] | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const { busy, error, run } = useSubmit();

  async function search(e: React.FormEvent) {
    e.preventDefault();
    // The query goes in the request body, so it never lands in server or proxy logs.
    const res = await run(() =>
      api<{ results: AdminClient[] }>("/admin/clients/search/", {
        method: "POST",
        body: { query },
      }),
    );
    if (res) {
      setResults(res.results);
      setOpenId(res.results.length === 1 ? res.results[0]!.id : null);
    }
  }

  return (
    <div className="space-y-6">
      <PageTitle
        title="Clients"
        intro="Find a client by their exact email or mobile number. You see their account and session history, never notes or chat."
      />
      <Card>
        <form onSubmit={search} className="flex flex-wrap items-end gap-3" noValidate>
          <div className="min-w-64 flex-1">
            <Field label="Email or mobile number">
              {(p) => (
                <input
                  {...p}
                  autoComplete="off"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              )}
            </Field>
          </div>
          <Button type="submit" busy={busy} disabled={!query.trim()}>
            Search
          </Button>
        </form>
      </Card>
      {error && <Notice tone="error">{error}</Notice>}
      {results && results.length === 0 && (
        <p className="text-navy-600">
          No client has that email or mobile number. Check it&apos;s typed in full.
        </p>
      )}
      {openId && <ClientDetail id={openId} />}
    </div>
  );
}

function ClientDetail({ id }: { id: string }) {
  const fetcher = useCallback(() => api<AdminClientDetail>(`/admin/clients/${id}/`), [id]);
  const { data: c, error } = useLoad(fetcher, "Couldn't load this client.");

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!c) return <Loading />;

  return (
    <div className="space-y-6">
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-navy-900">{c.full_name}</h2>
          <StatusPill tone={c.is_active ? "success" : "warn"}>
            {c.is_active ? "Active" : "Closed"}
          </StatusPill>
        </div>
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <Item label="Name shown to doctors">{c.display_name || c.full_name}</Item>
          <Item label="Joined">{formatDate(c.created_at)}</Item>
          <Item label="Email">{c.email}</Item>
          <Item label="Mobile">{c.phone}</Item>
        </dl>
        <p className="text-sm text-navy-600">
          Contact details are for account support only. Never pass them to a doctor.
        </p>
      </Card>

      <Card className="space-y-3">
        <h2 className="text-lg font-semibold text-navy-900">Consents</h2>
        {c.consents.length === 0 ? (
          <p className="text-navy-600">None recorded.</p>
        ) : (
          <ul className="divide-y divide-line text-sm">
            {c.consents.map((k) => (
              <li key={`${k.consent_type}-${k.granted_at}`} className="py-2 text-navy-800">
                {k.consent_type} (version {k.policy_version}), given {formatDateTime(k.granted_at)}
                {k.withdrawn_at && `, withdrawn ${formatDateTime(k.withdrawn_at)}`}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="space-y-3">
        <h2 className="text-lg font-semibold text-navy-900">Sessions</h2>
        {c.bookings.length === 0 ? (
          <p className="text-navy-600">No sessions yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line text-navy-800">
                <tr>
                  <th scope="col" className="py-2 font-semibold">
                    When
                  </th>
                  <th scope="col" className="py-2 font-semibold">
                    Doctor
                  </th>
                  <th scope="col" className="py-2 font-semibold">
                    Status
                  </th>
                  <th scope="col" className="py-2 text-right font-semibold">
                    Fee
                  </th>
                  <th scope="col" className="py-2 text-right font-semibold">
                    Refunded
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-navy-800">
                {c.bookings.map((b) => (
                  <tr key={b.id}>
                    <td className="py-2">
                      <Link
                        href={`/admin/bookings/${b.id}`}
                        className="font-semibold text-teal-800 underline"
                      >
                        {formatDateTime(b.start_at)}
                      </Link>
                    </td>
                    <td className="py-2">{b.doctor_name}</td>
                    <td className="py-2">
                      <StatusPill>{BOOKING_STATUS_LABELS_NEUTRAL[b.status]}</StatusPill>
                    </td>
                    <td className="py-2 text-right">{rupees(b.fee_paise)}</td>
                    <td className="py-2 text-right">
                      {b.refund_paise ? rupees(b.refund_paise) : "None"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-navy-600">{label}</dt>
      <dd className="font-semibold text-navy-900">{children}</dd>
    </div>
  );
}
