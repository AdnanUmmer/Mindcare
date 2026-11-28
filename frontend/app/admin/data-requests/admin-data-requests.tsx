"use client";

import { useCallback, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Field, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

interface AdminDataRequest {
  id: string;
  user_id: string;
  role: string;
  kind: "access" | "correction" | "erasure";
  status: "pending" | "completed" | "rejected";
  details: string;
  response_note: string;
  created_at: string;
  due_by: string;
  completed_at: string | null;
}

const KIND: Record<AdminDataRequest["kind"], string> = {
  access: "Copy of data (automatic)",
  correction: "Correction",
  erasure: "Account deletion (automatic)",
};

export function AdminDataRequests() {
  return <RequireRole roles={["admin"]}>{() => <Inner />}</RequireRole>;
}

function Inner() {
  const fetcher = useCallback(() => api<AdminDataRequest[]>("/admin/data-requests/"), []);
  const { data: items, error, reload: load } = useLoad(fetcher, "Couldn't load data requests.");

  if (error && !items) return <Notice tone="error">{error}</Notice>;
  if (!items) return <Loading />;
  const pending = items.filter((r) => r.status === "pending");
  const done = items.filter((r) => r.status !== "pending");
  return (
    <div className="space-y-8">
      <PageTitle
        title="Data requests"
        intro="Copies of data and account deletions happen automatically, and you never see their contents. Corrections need you."
      />
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-navy-900">Waiting for you</h2>
        {pending.length === 0 ? (
          <p className="text-navy-600">Nothing waiting.</p>
        ) : (
          pending.map((r) => <Pending key={r.id} req={r} onDone={load} />)
        )}
      </section>
      {done.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-lg font-semibold text-navy-900">History</h2>
          <ul className="divide-y divide-line rounded-2xl border border-line bg-white">
            {done.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
                <span className="font-semibold text-navy-800">{KIND[r.kind]}</span>
                <span className="text-navy-600">{r.role}</span>
                <StatusPill tone={r.status === "completed" ? "success" : "info"}>
                  {r.status}
                </StatusPill>
                <span className="text-navy-600">{formatDateTime(r.created_at)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function Pending({ req, onDone }: { req: AdminDataRequest; onDone: () => Promise<void> }) {
  const [changes, setChanges] = useState({
    full_name: "",
    email: "",
    phone: "",
    date_of_birth: "",
  });
  const [note, setNote] = useState("");
  const { busy, error, fields, run } = useSubmit();

  async function apply() {
    const body = Object.fromEntries(Object.entries(changes).filter(([, v]) => v.trim()));
    const ok = await run(async () => {
      if (!Object.keys(body).length) {
        throw new ApiError(400, "Fill in the details to change.");
      }
      return api(`/admin/data-requests/${req.id}/correct/`, { method: "POST", body });
    });
    if (ok !== undefined) await onDone();
  }

  async function reject() {
    const ok = await run(() =>
      api(`/admin/data-requests/${req.id}/reject/`, { method: "POST", body: { note } }),
    );
    if (ok !== undefined) await onDone();
  }

  return (
    <div className="space-y-3 rounded-2xl border border-line bg-white p-4">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className="font-semibold text-navy-800">{KIND[req.kind]}</span>
        <span className="text-navy-600">
          {req.role} · <span className="font-mono text-xs">{req.user_id}</span>
        </span>
        <span className="text-navy-600">Answer by {formatDate(req.due_by)}</span>
      </div>
      <p className="whitespace-pre-line rounded-xl bg-offwhite p-3 text-navy-800">{req.details}</p>
      {error && <Notice tone="error">{error}</Notice>}
      <div className="grid gap-3 sm:grid-cols-2">
        {(
          [
            ["full_name", "Full name"],
            ["email", "Email"],
            ["phone", "Mobile number"],
            ["date_of_birth", "Date of birth (YYYY-MM-DD)"],
          ] as const
        ).map(([key, label]) => (
          <Field
            key={key}
            label={`New ${label.toLowerCase()} (leave blank to keep)`}
            errors={fields[key]}
          >
            {(p) => (
              <input
                {...p}
                value={changes[key]}
                onChange={(e) => setChanges({ ...changes, [key]: e.target.value })}
              />
            )}
          </Field>
        ))}
      </div>
      <Button onClick={apply} busy={busy}>
        Apply correction
      </Button>
      <div className="space-y-2 border-t border-line pt-3">
        <Field label="Or reply without changing anything">
          {(p) => <input {...p} value={note} onChange={(e) => setNote(e.target.value)} />}
        </Field>
        <Button variant="secondary" onClick={reject} busy={busy} disabled={!note.trim()}>
          Reply and close
        </Button>
      </div>
    </div>
  );
}
