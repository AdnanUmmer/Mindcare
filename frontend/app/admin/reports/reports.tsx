"use client";

import { useCallback, useState } from "react";

import { signedRupees, weekLabel } from "@/app/doctor/earnings/earnings";
import { RequireRole } from "@/components/guard";
import { Button, Card, Field, Loading, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { istDateKey, rupees } from "@/lib/format";
import { useLoad } from "@/lib/use-load";

interface Summary {
  sessions: Record<
    | "completed"
    | "no_show_client"
    | "cancelled_client"
    | "cancelled_doctor"
    | "completed_video"
    | "completed_chat",
    number
  >;
  money: Record<
    "charged_paise" | "commission_paise" | "doctor_share_paise" | "refunds_paise" | "on_hold_paise",
    number
  >;
}

interface PayoutRow {
  id: string;
  doctor_name: string;
  razorpay_account_id: string;
  period_start: string;
  gross_paise: number;
  commission_paise: number;
  net_paise: number;
  item_count: number;
}

/** Monday (India date) of the week before the one containing `today`. Exported for tests. */
export function lastWeekStart(today: string): string {
  const d = new Date(`${today}T00:00:00Z`);
  const monday = new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * 86_400_000);
  return new Date(monday.getTime() - 7 * 86_400_000).toISOString().slice(0, 10);
}

export function Reports() {
  return <RequireRole roles={["admin"]}>{() => <Inner />}</RequireRole>;
}

function Inner() {
  const today = istDateKey(new Date());
  // The last 30 days, so a quiet start to the month doesn't open on a page of zeros.
  const monthAgo = new Date(Date.parse(`${today}T00:00:00Z`) - 29 * 86400000)
    .toISOString()
    .slice(0, 10);
  const [range, setRange] = useState({ from: monthAgo, to: today });
  // The range shown is the one last submitted, not the one being typed.
  const [shown, setShown] = useState(range);
  const [week, setWeek] = useState(lastWeekStart(today));

  const summaryFetcher = useCallback(
    () => api<Summary>(`/admin/reports/summary/?from=${shown.from}&to=${shown.to}`),
    [shown],
  );
  const { data: summary, error } = useLoad(summaryFetcher, "Couldn't load the report.");

  const payoutFetcher = useCallback(() => api<PayoutRow[]>(`/admin/payouts/?week=${week}`), [week]);
  const { data: payouts, error: payoutError } = useLoad(
    payoutFetcher,
    "Couldn't load the weekly statements.",
  );

  const tiles = summary
    ? [
        ["Completed sessions", String(summary.sessions.completed)],
        ["Charged", rupees(summary.money.charged_paise)],
        ["MindCare commission", rupees(summary.money.commission_paise)],
        ["Doctors' share", rupees(summary.money.doctor_share_paise)],
        ["Refunded", rupees(summary.money.refunds_paise)],
        ["On hold now", rupees(summary.money.on_hold_paise)],
      ]
    : [];

  return (
    <div className="space-y-8">
      <PageTitle title="Reports" intro="Dates are India time. No client details appear here." />

      <Card className="space-y-4">
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            setShown({ ...range });
          }}
        >
          <Field label="From">
            {(p) => (
              <input
                {...p}
                type="date"
                value={range.from}
                onChange={(e) => setRange({ ...range, from: e.target.value })}
              />
            )}
          </Field>
          <Field label="To">
            {(p) => (
              <input
                {...p}
                type="date"
                value={range.to}
                onChange={(e) => setRange({ ...range, to: e.target.value })}
              />
            )}
          </Field>
          <Button type="submit" variant="secondary">
            Show
          </Button>
        </form>
        {error && <Notice tone="error">{error}</Notice>}
        {!summary && !error && <Loading />}
        {summary && (
          <>
            <dl className="grid gap-3 sm:grid-cols-3">
              {tiles.map(([label, value]) => (
                <div key={label} className="rounded-xl bg-offwhite p-4">
                  <dt className="text-sm text-navy-600">{label}</dt>
                  <dd className="text-xl font-semibold text-navy-900">{value}</dd>
                </div>
              ))}
            </dl>
            <p className="text-sm text-navy-600">
              {summary.sessions.completed_video} video and {summary.sessions.completed_chat} chat
              completed · {summary.sessions.no_show_client} client no-shows ·{" "}
              {summary.sessions.cancelled_client} cancelled by clients ·{" "}
              {summary.sessions.cancelled_doctor} cancelled by doctors
            </p>
          </>
        )}
      </Card>

      <Card className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-navy-900">Weekly statements</h2>
            <p className="text-sm text-navy-600">Week of {weekLabel(week)}</p>
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Any day in the week">
              {(p) => (
                <input
                  {...p}
                  type="date"
                  value={week}
                  onChange={(e) => e.target.value && setWeek(mondayOf(e.target.value))}
                />
              )}
            </Field>
            <a
              href={`/api/v1/admin/payouts/export.csv?week=${week}`}
              className="pb-2.5 text-sm font-semibold text-teal-800 underline"
            >
              Download CSV
            </a>
          </div>
        </div>
        {payoutError ? (
          <Notice tone="error">{payoutError}</Notice>
        ) : !payouts ? (
          <Loading />
        ) : payouts.length === 0 ? (
          <p className="text-navy-600">No statements for this week.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line text-navy-800">
                <tr>
                  <th className="py-2 font-semibold">Doctor</th>
                  <th className="py-2 font-semibold">Linked account</th>
                  <th className="py-2 text-right font-semibold">Lines</th>
                  <th className="py-2 text-right font-semibold">Charged</th>
                  <th className="py-2 text-right font-semibold">Commission</th>
                  <th className="py-2 text-right font-semibold">Doctor net</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-navy-800">
                {payouts.map((p) => (
                  <tr key={p.id}>
                    <td className="py-2">{p.doctor_name}</td>
                    <td className="py-2 font-mono text-xs">{p.razorpay_account_id || "None"}</td>
                    <td className="py-2 text-right">{p.item_count}</td>
                    <td className="py-2 text-right">{signedRupees(p.gross_paise)}</td>
                    <td className="py-2 text-right">{signedRupees(p.commission_paise)}</td>
                    <td className="py-2 text-right font-semibold">{signedRupees(p.net_paise)}</td>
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

/** The Monday of the week containing an India date. Exported for tests. */
export function mondayOf(day: string): string {
  const d = new Date(`${day}T00:00:00Z`);
  return new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * 86_400_000).toISOString().slice(0, 10);
}
