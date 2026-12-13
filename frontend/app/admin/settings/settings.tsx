"use client";

import { useCallback, useEffect, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Card, Checkbox, Field, Loading, Notice, PageTitle } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { BlockedMedicine } from "@/lib/types";
import { useSubmit } from "@/lib/use-submit";

export function Settings() {
  return (
    <RequireRole roles={["admin"]}>
      {() => (
        <div className="space-y-8">
          <PageTitle
            title="Settings"
            intro="Every change saves a new version and is recorded in the audit log. Existing bookings keep the terms they were made under."
          />
          <VersionedForm
            title="Platform"
            url="/admin/settings/"
            unwrap={unwrapPlatform}
            fields={PLATFORM_FIELDS}
            after={outsideLimitsMessage}
          />
          <VersionedForm
            title="Cancellation policy"
            url="/admin/cancellation-rules/"
            unwrap={unwrapPlain}
            fields={CANCELLATION_FIELDS}
          />
          <CatalogEditor
            title="Languages"
            url="/admin/languages/"
            keyField="code"
            keyLabel="Code (for example te)"
          />
          <CatalogEditor
            title="Specialties"
            url="/admin/specialties/"
            keyField="slug"
            keyLabel="Short ID (for example anxiety)"
          />
          <BlockedMedicines />
        </div>
      )}
    </RequireRole>
  );
}

type Unit = "rupees" | "percent" | "minutes" | "hours";
interface FieldDef {
  name: string;
  label: string;
  unit: Unit;
}
type Versioned = Record<string, number | string | null> & {
  version: number;
  effective_from: string;
};

const PLATFORM_FIELDS: FieldDef[] = [
  { name: "commission_bps", label: "Commission", unit: "percent" },
  { name: "video_fee_floor_paise", label: "Video fee floor", unit: "rupees" },
  { name: "video_fee_default_paise", label: "Video fee default", unit: "rupees" },
  { name: "video_fee_ceiling_paise", label: "Video fee ceiling", unit: "rupees" },
  { name: "chat_fee_floor_paise", label: "Chat fee floor", unit: "rupees" },
  { name: "chat_fee_default_paise", label: "Chat fee default", unit: "rupees" },
  { name: "chat_fee_ceiling_paise", label: "Chat fee ceiling", unit: "rupees" },
  { name: "lead_time_minutes", label: "Minimum booking notice", unit: "minutes" },
];

const CANCELLATION_FIELDS: FieldDef[] = [
  { name: "free_before_hours", label: "Free cancellation if more than", unit: "hours" },
  { name: "partial_from_hours", label: "Partial fee applies from", unit: "hours" },
  { name: "partial_fee_bps", label: "Partial cancellation fee", unit: "percent" },
  { name: "late_fee_bps", label: "Late cancellation fee", unit: "percent" },
  { name: "no_show_fee_bps", label: "No-show fee", unit: "percent" },
  { name: "doctor_cancel_refund_bps", label: "Refund when the doctor cancels", unit: "percent" },
];

// Module-level so their identity is stable: VersionedForm uses them as effect dependencies.
const unwrapPlatform = (r: unknown) => (r as { settings?: Versioned }).settings ?? (r as Versioned);
const unwrapPlain = (r: unknown) => r as Versioned;
const outsideLimitsMessage = (r: unknown) => {
  const n = (r as { doctors_outside_limits?: number }).doctors_outside_limits;
  return n
    ? `${n} doctor${n === 1 ? " has" : "s have"} fees outside the new limits. Update them from the verification pages.`
    : null;
};

const SUFFIX: Record<Unit, string> = { rupees: "₹", percent: "%", minutes: "min", hours: "hours" };

/** API value → what the admin types. Exported for tests. */
export function toDisplay(unit: Unit, value: number): string {
  if (unit === "rupees" || unit === "percent") return String(value / 100);
  return String(value);
}

/** What the admin typed → API value, or NaN. Exported for tests. */
export function fromDisplay(unit: Unit, text: string): number {
  if (!/^\d+(\.\d{1,2})?$/.test(text.trim())) return Number.NaN;
  const n = Number(text);
  return unit === "rupees" || unit === "percent" ? Math.round(n * 100) : Math.round(n);
}

function VersionedForm({
  title,
  url,
  fields,
  unwrap,
  after,
}: {
  title: string;
  url: string;
  fields: FieldDef[];
  unwrap: (r: unknown) => Versioned;
  after?: (r: unknown) => string | null;
}) {
  const [current, setCurrent] = useState<Versioned | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const { busy, error, fields: errors, run } = useSubmit();

  const show = useCallback(
    (v: Versioned) => {
      setCurrent(v);
      setValues(
        Object.fromEntries(fields.map((f) => [f.name, toDisplay(f.unit, Number(v[f.name]))])),
      );
    },
    [fields],
  );

  useEffect(() => {
    void api(url).then((r) => show(unwrap(r)));
  }, [url, unwrap, show]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!current) return;
    setMessage(null);
    const changes: Record<string, number> = {};
    const bad: Record<string, string[]> = {};
    for (const f of fields) {
      const n = fromDisplay(f.unit, values[f.name] ?? "");
      if (Number.isNaN(n)) bad[f.name] = ["Enter a number."];
      else if (n !== Number(current[f.name])) changes[f.name] = n;
    }
    const res = await run(async () => {
      if (Object.keys(bad).length)
        throw new ApiError(400, "Please check the highlighted fields.", bad);
      if (!Object.keys(changes).length) throw new ApiError(400, "Nothing has changed.");
      return api(url, { method: "POST", body: changes });
    });
    if (res) {
      show(unwrap(res));
      setMessage(after?.(res) ?? null);
    }
  }

  if (!current) return <Loading />;
  return (
    <Card>
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        <div>
          <h2 className="text-lg font-semibold text-navy-900">{title}</h2>
          <p className="text-sm text-navy-600">
            Version {current.version}, in effect since {formatDateTime(current.effective_from)}
          </p>
        </div>
        {error && <Notice tone="error">{error}</Notice>}
        {message && <Notice tone="warn">{message}</Notice>}
        <div className="grid gap-5 sm:grid-cols-2">
          {fields.map((f) => (
            <Field key={f.name} label={`${f.label} (${SUFFIX[f.unit]})`} errors={errors[f.name]}>
              {(p) => (
                <input
                  {...p}
                  inputMode="decimal"
                  value={values[f.name] ?? ""}
                  onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
                />
              )}
            </Field>
          ))}
        </div>
        <Button type="submit" busy={busy}>
          Save as new version
        </Button>
      </form>
    </Card>
  );
}

interface CatalogItem {
  code?: string;
  slug?: string;
  name: string;
  is_active: boolean;
}

function CatalogEditor({
  title,
  url,
  keyField,
  keyLabel,
}: {
  title: string;
  url: string;
  keyField: "code" | "slug";
  keyLabel: string;
}) {
  const [items, setItems] = useState<CatalogItem[] | null>(null);
  const [newKey, setNewKey] = useState("");
  const [newName, setNewName] = useState("");
  const add = useSubmit();
  const toggle = useSubmit();

  const load = useCallback(() => api<CatalogItem[]>(url).then(setItems), [url]);
  useEffect(() => {
    void load();
  }, [load]);

  async function onAdd(e: React.FormEvent) {
    e.preventDefault();
    const ok = await add.run(() =>
      api(url, { method: "POST", body: { [keyField]: newKey.trim(), name: newName.trim() } }),
    );
    if (ok !== undefined) {
      setNewKey("");
      setNewName("");
      await load();
    }
  }

  async function setActive(item: CatalogItem, active: boolean) {
    const ok = await toggle.run(() =>
      api(`${url}${item[keyField]}/`, { method: "PATCH", body: { is_active: active } }),
    );
    if (ok !== undefined) await load();
  }

  return (
    <Card className="space-y-4">
      <h2 className="text-lg font-semibold text-navy-900">{title}</h2>
      {toggle.error && <Notice tone="error">{toggle.error}</Notice>}
      {!items ? (
        <Loading />
      ) : items.length === 0 ? (
        <p className="text-navy-600">None yet.</p>
      ) : (
        <ul className="grid gap-2 sm:grid-cols-2">
          {items.map((item) => (
            <li key={item[keyField]}>
              <Checkbox
                label={
                  <>
                    {item.name} <span className="text-navy-600">({item[keyField]})</span>
                    {!item.is_active && <span className="text-navy-600"> · hidden</span>}
                  </>
                }
                checked={item.is_active}
                onChange={(v) => setActive(item, v)}
              />
            </li>
          ))}
        </ul>
      )}
      <p className="text-sm text-navy-600">
        Untick to hide from new profiles and searches. Items are never deleted, because existing
        profiles may use them.
      </p>
      <form
        onSubmit={onAdd}
        className="grid gap-4 rounded-xl bg-offwhite p-4 sm:grid-cols-3"
        noValidate
      >
        <Field label={keyLabel} errors={add.fields[keyField]}>
          {(p) => <input {...p} value={newKey} onChange={(e) => setNewKey(e.target.value)} />}
        </Field>
        <Field label="Name" errors={add.fields.name}>
          {(p) => <input {...p} value={newName} onChange={(e) => setNewName(e.target.value)} />}
        </Field>
        <div className="flex items-end">
          <Button type="submit" busy={add.busy}>
            Add
          </Button>
        </div>
        {add.error && !Object.keys(add.fields).length && (
          <div className="sm:col-span-3">
            <Notice tone="error">{add.error}</Notice>
          </div>
        )}
      </form>
    </Card>
  );
}

/** Medicines that can't be prescribed by teleconsultation (decision of 2026-12-13). */
function BlockedMedicines() {
  const [items, setItems] = useState<BlockedMedicine[] | null>(null);
  const [name, setName] = useState("");
  const [reason, setReason] = useState("");
  const [removing, setRemoving] = useState<BlockedMedicine | null>(null);
  const add = useSubmit();
  const remove = useSubmit();

  const load = useCallback(
    () => api<BlockedMedicine[]>("/admin/blocked-medicines/").then(setItems),
    [],
  );
  useEffect(() => {
    void load();
  }, [load]);

  async function onAdd(e: React.FormEvent) {
    e.preventDefault();
    const ok = await add.run(() =>
      api("/admin/blocked-medicines/", { method: "POST", body: { name, reason } }),
    );
    if (ok !== undefined) {
      setName("");
      setReason("");
      await load();
    }
  }

  async function onRemove(item: BlockedMedicine) {
    const ok = await remove.run(() =>
      api(`/admin/blocked-medicines/${item.id}/`, { method: "DELETE" }),
    );
    setRemoving(null);
    if (ok !== undefined) await load();
  }

  return (
    <Card className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-navy-900">
          Medicines doctors can&apos;t prescribe
        </h2>
        <p className="text-sm text-navy-600">
          Schedule X and NDPS medicines can&apos;t be prescribed by teleconsultation. A prescription
          naming any of these (as a whole word, any case) is refused. This is a starting list: have
          your lawyer confirm it.
        </p>
      </div>
      {remove.error && <Notice tone="error">{remove.error}</Notice>}
      {!items ? (
        <Loading />
      ) : (
        <ul className="divide-y divide-line">
          {items.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
              <span className="min-w-40 flex-1">
                <span className="font-semibold capitalize text-navy-900">{item.name}</span>
                {item.reason && <span className="text-navy-600"> · {item.reason}</span>}
              </span>
              {removing?.id === item.id ? (
                <>
                  <Button variant="danger" busy={remove.busy} onClick={() => onRemove(item)}>
                    Yes, allow it
                  </Button>
                  <Button variant="quiet" onClick={() => setRemoving(null)}>
                    Keep blocked
                  </Button>
                </>
              ) : (
                <Button variant="quiet" onClick={() => setRemoving(item)}>
                  Unblock
                  <span className="sr-only"> {item.name}</span>
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      <form
        onSubmit={onAdd}
        className="grid gap-4 rounded-xl bg-offwhite p-4 sm:grid-cols-3"
        noValidate
      >
        <Field label="Generic name" errors={add.fields.name}>
          {(p) => <input {...p} value={name} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Field label="Reason (optional)" errors={add.fields.reason}>
          {(p) => <input {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}
        </Field>
        <div className="flex items-end">
          <Button type="submit" busy={add.busy} disabled={!name.trim()}>
            Block
          </Button>
        </div>
        {add.error && !Object.keys(add.fields).length && (
          <div className="sm:col-span-3">
            <Notice tone="error">{add.error}</Notice>
          </div>
        )}
      </form>
    </Card>
  );
}
