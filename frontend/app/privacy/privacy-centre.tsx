"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Card, Field, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Me } from "@/lib/types";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

interface DataRequest {
  id: string;
  kind: "access" | "correction" | "erasure";
  status: "pending" | "completed" | "rejected";
  response_note: string;
  created_at: string;
  completed_at: string | null;
  export_available: boolean;
  export_expires_at: string | null;
}

const KIND_LABELS: Record<DataRequest["kind"], string> = {
  access: "Copy of my data",
  correction: "Correct my details",
  erasure: "Delete my account",
};

export function PrivacyCentre() {
  return <RequireRole roles={["client", "doctor"]}>{(me) => <Inner me={me} />}</RequireRole>;
}

function Inner({ me }: { me: Me }) {
  const fetcher = useCallback(() => api<DataRequest[]>("/me/data-requests/"), []);
  const {
    data: requests,
    error,
    reload: load,
  } = useLoad(fetcher, "We couldn't load your requests.");

  if (error && !requests) return <Notice tone="error">{error}</Notice>;
  if (!requests) return <Loading />;
  return (
    <div className="space-y-8">
      <PageTitle
        title="Your data"
        intro="Under India's Digital Personal Data Protection Act you can get a copy of your data, correct it, or delete your account."
      />
      <AccessCard onDone={load} role={me.role} />
      <CorrectionCard onDone={load} />
      <ErasureCard role={me.role} />
      {requests.length > 0 && (
        <Card className="space-y-3">
          <h2 className="text-lg font-semibold text-navy-900">Your requests</h2>
          <ul className="divide-y divide-line">
            {requests.map((r) => (
              <li key={r.id} className="space-y-1 py-3">
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-semibold text-navy-800">{KIND_LABELS[r.kind]}</span>
                  <StatusPill tone={r.status === "completed" ? "success" : "info"}>
                    {r.status === "pending"
                      ? "Waiting for review"
                      : r.status === "completed"
                        ? "Done"
                        : "Not done"}
                  </StatusPill>
                  <span className="text-sm text-navy-600">{formatDateTime(r.created_at)}</span>
                </div>
                {r.response_note && <p className="text-sm text-navy-800">{r.response_note}</p>}
                {r.export_available && (
                  <p className="text-sm">
                    <a
                      href={`/api/v1/me/data-requests/${r.id}/export/`}
                      className="font-semibold text-teal-800 underline"
                    >
                      Download your data
                    </a>{" "}
                    <span className="text-navy-600">
                      (available until {formatDate(r.export_expires_at!)})
                    </span>
                  </p>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

function AccessCard({ onDone, role }: { onDone: () => Promise<void>; role: Me["role"] }) {
  const { busy, error, run } = useSubmit();
  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold text-navy-900">Get a copy of your data</h2>
      <p className="text-navy-800">
        {role === "client"
          ? "Includes your account, bookings and payments, chat messages, reviews and your doctors' notes about you."
          : "Includes your account, professional profile, sessions and the reviews you've received."}{" "}
        It&apos;s prepared straight away and only you can download it. MindCare staff never see it.
      </p>
      {error && <Notice tone="error">{error}</Notice>}
      <Button
        busy={busy}
        onClick={async () => {
          const ok = await run(() =>
            api("/me/data-requests/", { method: "POST", body: { kind: "access" } }),
          );
          if (ok !== undefined) await onDone();
        }}
      >
        Prepare my data
      </Button>
    </Card>
  );
}

function CorrectionCard({ onDone }: { onDone: () => Promise<void> }) {
  const [details, setDetails] = useState("");
  const [sent, setSent] = useState(false);
  const { busy, error, fields, run } = useSubmit();
  return (
    <Card>
      <form
        className="space-y-3"
        noValidate
        onSubmit={async (e) => {
          e.preventDefault();
          const ok = await run(() =>
            api("/me/data-requests/", { method: "POST", body: { kind: "correction", details } }),
          );
          if (ok !== undefined) {
            setDetails("");
            setSent(true);
            await onDone();
          }
        }}
      >
        <h2 className="text-lg font-semibold text-navy-900">Correct your details</h2>
        <p className="text-navy-800">
          Tell us what&apos;s wrong with your name, email, phone number or date of birth. Our team
          will check and update it.
        </p>
        {sent && <Notice tone="success">Thanks. We&apos;ll review your request.</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
        <Field label="What needs correcting?" errors={fields.details}>
          {(p) => (
            <textarea
              {...p}
              rows={3}
              maxLength={2000}
              value={details}
              onChange={(e) => setDetails(e.target.value)}
            />
          )}
        </Field>
        <Button type="submit" variant="secondary" busy={busy} disabled={!details.trim()}>
          Send request
        </Button>
      </form>
    </Card>
  );
}

function ErasureCard({ role }: { role: Me["role"] }) {
  const router = useRouter();
  const { logout } = useSession();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const { busy, error, run } = useSubmit();

  async function erase(e: React.FormEvent) {
    e.preventDefault();
    const ok = await run(() =>
      api("/me/data-requests/", { method: "POST", body: { kind: "erasure", password } }),
    );
    if (ok !== undefined) {
      await logout().catch(() => {});
      router.replace("/?deleted=1");
    }
  }

  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold text-navy-900">Delete your account</h2>
      <p className="text-navy-800">
        Your name, email, phone number and date of birth are removed straight away and you
        won&apos;t be able to log in.{" "}
        {role === "client"
          ? "By law we must keep session records, notes and payment records for a period. They're cut off from your identity and deleted when that period ends."
          : "Session and payment records are kept for the period the law requires."}
      </p>
      {!open ? (
        <Button variant="danger" onClick={() => setOpen(true)}>
          Delete my account
        </Button>
      ) : (
        <form onSubmit={erase} className="space-y-3 rounded-xl bg-offwhite p-4" noValidate>
          <p className="font-semibold text-navy-800">This can&apos;t be undone.</p>
          {error && <Notice tone="error">{error}</Notice>}
          <Field label="Enter your password to confirm">
            {(p) => (
              <input
                {...p}
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            )}
          </Field>
          <div className="flex gap-3">
            <Button type="submit" variant="danger" busy={busy} disabled={!password}>
              Delete my account
            </Button>
            <Button variant="quiet" onClick={() => setOpen(false)}>
              Keep my account
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}
