"use client";

import { useCallback, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Field, Loading, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { loadErrorMessage, useLoad } from "@/lib/use-load";

interface Entry {
  seq: number;
  at: string;
  actor: string | null;
  actor_role: string;
  action: string;
  target_type: string;
  target_id: string;
  metadata: Record<string, unknown>;
}

interface Page {
  results: Entry[];
  next_before_seq: number | null;
}

function fetchPage(filter: string, before: number | null): Promise<Page> {
  const qs = new URLSearchParams({ limit: "50" });
  if (filter) qs.set("action", filter);
  if (before !== null) qs.set("before_seq", String(before));
  return api<Page>(`/admin/audit-log/?${qs}`);
}

export function AuditLog() {
  return <RequireRole roles={["admin"]}>{() => <AuditLogInner />}</RequireRole>;
}

function AuditLogInner() {
  const [action, setAction] = useState("");
  const [applied, setApplied] = useState("");
  // Older pages fetched with "Load older entries", for the filter they were fetched under.
  const [older, setOlder] = useState<{ filter: string; page: Page } | null>(null);
  const [moreError, setMoreError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const fetcher = useCallback(() => fetchPage(applied, null), [applied]);
  const { data: first, error: firstError } = useLoad(fetcher, "Couldn't load the audit log.");

  const extra = older?.filter === applied ? older.page : null;
  const entries = first ? [...first.results, ...(extra?.results ?? [])] : null;
  const next = extra ? extra.next_before_seq : (first?.next_before_seq ?? null);
  const error = firstError ?? moreError;

  async function loadOlder(before: number) {
    setBusy(true);
    setMoreError(null);
    try {
      const page = await fetchPage(applied, before);
      setOlder({
        filter: applied,
        page: {
          results: [...(extra?.results ?? []), ...page.results],
          next_before_seq: page.next_before_seq,
        },
      });
    } catch (err) {
      setMoreError(loadErrorMessage(err, "Couldn't load older entries."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageTitle
        title="Audit log"
        intro="Every sign-in, review and settings change, newest first. Entries hold IDs and field names only, never personal or clinical details. They can't be edited."
      />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          setMoreError(null);
          setApplied(action.trim());
        }}
        className="flex flex-wrap items-end gap-3"
      >
        <div className="w-72">
          <Field label="Filter by action" hint="For example doctor.approve or settings.update">
            {(p) => <input {...p} value={action} onChange={(e) => setAction(e.target.value)} />}
          </Field>
        </div>
        <Button type="submit" variant="secondary">
          Filter
        </Button>
      </form>
      {error && <Notice tone="error">{error}</Notice>}
      {!entries ? (
        <Loading />
      ) : entries.length === 0 ? (
        <p className="text-navy-600">No entries.</p>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-line bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line bg-offwhite text-navy-800">
              <tr>
                <th scope="col" className="px-4 py-3 font-semibold">
                  #
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  When
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Who
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Action
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Target
                </th>
                <th scope="col" className="px-4 py-3 font-semibold">
                  Details
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line align-top">
              {entries.map((e) => (
                <tr key={e.seq}>
                  <td className="px-4 py-2 text-navy-600">{e.seq}</td>
                  <td className="whitespace-nowrap px-4 py-2 text-navy-800">
                    {formatDateTime(e.at)}
                  </td>
                  <td className="px-4 py-2 text-navy-800">
                    {e.actor_role || "system"}
                    {e.actor && (
                      <span className="block font-mono text-xs text-navy-600">{e.actor}</span>
                    )}
                  </td>
                  <td className="px-4 py-2 font-mono text-navy-800">{e.action}</td>
                  <td className="px-4 py-2 text-navy-800">
                    {e.target_type}
                    {e.target_id && (
                      <span className="block font-mono text-xs text-navy-600">{e.target_id}</span>
                    )}
                  </td>
                  <td className="px-4 py-2 font-mono text-xs text-navy-600">
                    {Object.keys(e.metadata).length ? JSON.stringify(e.metadata) : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {next !== null && (
        <Button variant="secondary" busy={busy} onClick={() => loadOlder(next)}>
          Load older entries
        </Button>
      )}
    </div>
  );
}
