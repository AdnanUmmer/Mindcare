"use client";

import { useEffect, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Card, Loading, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { rupees } from "@/lib/format";

interface Statement {
  id: string;
  period_start: string;
  period_end: string;
  gross_paise: number;
  commission_paise: number;
  net_paise: number;
  item_count: number;
}

interface Line {
  date: string;
  session_type: "video" | "chat";
  kind: "session" | "adjustment";
  charge_paise: number;
  commission_paise: number;
  net_paise: number;
}

/** "2026-01-05" (Monday) → "5 to 11 Jan 2026". Exported for tests. */
export function weekLabel(periodStart: string): string {
  const start = new Date(`${periodStart}T00:00:00Z`);
  const end = new Date(start.getTime() + 6 * 86_400_000);
  const day = new Intl.DateTimeFormat("en-IN", { day: "numeric", timeZone: "UTC" });
  const full = new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
  return `${day.format(start)} to ${full.format(end)}`;
}

/** Money that can be negative (adjustments). */
export function signedRupees(paise: number): string {
  return paise < 0 ? `−${rupees(-paise)}` : rupees(paise);
}

export function Earnings() {
  return <RequireRole roles={["doctor"]}>{() => <Inner />}</RequireRole>;
}

function Inner() {
  const [data, setData] = useState<{ on_hold_paise: number; statements: Statement[] } | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [lines, setLines] = useState<Record<string, Line[]>>({});

  useEffect(() => {
    void api<typeof data>("/doctor/payouts/").then(setData);
  }, []);

  async function toggle(id: string) {
    setOpen(open === id ? null : id);
    if (!lines[id]) {
      const detail = await api<{ items: Line[] }>(`/doctor/payouts/${id}/`);
      setLines((l) => ({ ...l, [id]: detail.items }));
    }
  }

  if (!data) return <Loading />;
  return (
    <div className="space-y-6">
      <PageTitle
        title="Earnings"
        intro="Your share of each session is sent to your Razorpay account once the session is over. Each Monday you get a statement for the week before (India time)."
      />
      <Card>
        <p className="text-navy-800">
          <span className="text-2xl font-semibold text-navy-900">{rupees(data.on_hold_paise)}</span>{" "}
          waiting to be released for sessions that haven&apos;t finished yet.
        </p>
      </Card>
      {data.statements.length === 0 ? (
        <p className="text-navy-600">No statements yet.</p>
      ) : (
        <ul className="space-y-3">
          {data.statements.map((s) => (
            <li key={s.id} className="rounded-2xl border border-line bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-navy-900">{weekLabel(s.period_start)}</p>
                  <p className="text-sm text-navy-600">
                    {s.item_count} {s.item_count === 1 ? "line" : "lines"} · charged{" "}
                    {signedRupees(s.gross_paise)} · MindCare commission{" "}
                    {signedRupees(s.commission_paise)}
                  </p>
                </div>
                <p className="text-lg font-semibold text-mint-700">{signedRupees(s.net_paise)}</p>
              </div>
              <Button
                variant="quiet"
                className="mt-2 px-0"
                aria-expanded={open === s.id}
                onClick={() => toggle(s.id)}
              >
                {open === s.id ? "Hide details" : "Show details"}
              </Button>
              {open === s.id && lines[s.id] && (
                <table className="mt-2 w-full text-left text-sm">
                  <thead className="text-navy-600">
                    <tr>
                      <th className="py-1 font-semibold">Date</th>
                      <th className="py-1 font-semibold">Session</th>
                      <th className="py-1 text-right font-semibold">Charged</th>
                      <th className="py-1 text-right font-semibold">Commission</th>
                      <th className="py-1 text-right font-semibold">You get</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line text-navy-800">
                    {lines[s.id]!.map((l, i) => (
                      <tr key={i}>
                        <td className="py-1">{l.date}</td>
                        <td className="py-1">
                          {l.session_type === "video" ? "Video" : "Chat"}
                          {l.kind === "adjustment" && " (adjustment)"}
                        </td>
                        <td className="py-1 text-right">{signedRupees(l.charge_paise)}</td>
                        <td className="py-1 text-right">{signedRupees(l.commission_paise)}</td>
                        <td className="py-1 text-right">{signedRupees(l.net_paise)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
