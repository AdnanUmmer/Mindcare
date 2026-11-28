"use client";

import { useCallback, useEffect, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Card, Checkbox, Field, Loading, Notice, PageTitle } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDate, shortTime } from "@/lib/format";
import { WEEKDAYS } from "@/lib/labels";
import type { AvailabilityException, AvailabilityRule } from "@/lib/types";
import { useSubmit } from "@/lib/use-submit";

export function Availability() {
  return <RequireRole roles={["doctor"]}>{() => <AvailabilityInner />}</RequireRole>;
}

function sessionTypes(v: { offers_video: boolean; offers_chat: boolean }) {
  return [v.offers_video && "Video", v.offers_chat && "Chat"].filter(Boolean).join(" and ");
}

function AvailabilityInner() {
  const [rules, setRules] = useState<AvailabilityRule[] | null>(null);
  const [exceptions, setExceptions] = useState<AvailabilityException[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [r, x] = await Promise.all([
        api<AvailabilityRule[]>("/doctor/availability/rules/"),
        api<AvailabilityException[]>("/doctor/availability/exceptions/"),
      ]);
      setRules(r);
      setExceptions(x);
    } catch (err) {
      setLoadError(err instanceof ApiError ? err.message : "We couldn't load your availability.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (loadError) return <Notice tone="error">{loadError}</Notice>;
  if (!rules) return <Loading />;

  return (
    <div className="space-y-8">
      <PageTitle
        title="Availability"
        intro="Times are in India time. Sessions are 50 minutes and start on the hour, with a 10-minute break between them. Clients can book at least 1 hour ahead and up to 4 weeks out."
      />

      <Card className="space-y-5">
        <h2 className="text-lg font-semibold text-navy-900">Weekly hours</h2>
        {rules.length === 0 ? (
          <p className="text-navy-600">No weekly hours yet. Add your first window below.</p>
        ) : (
          <ul className="divide-y divide-line">
            {rules.map((r) => (
              <RemovableRow
                key={r.id}
                url={`/doctor/availability/rules/${r.id}/`}
                onRemoved={load}
                label={`${WEEKDAYS[r.weekday]}, ${shortTime(r.start_time)} to ${shortTime(r.end_time)}`}
                detail={sessionTypes(r)}
              />
            ))}
          </ul>
        )}
        <AddRule onAdded={load} />
      </Card>

      <Card className="space-y-5">
        <h2 className="text-lg font-semibold text-navy-900">Days off and extra hours</h2>
        {exceptions.length === 0 ? (
          <p className="text-navy-600">Nothing planned.</p>
        ) : (
          <ul className="divide-y divide-line">
            {exceptions.map((x) => (
              <RemovableRow
                key={x.id}
                url={`/doctor/availability/exceptions/${x.id}/`}
                onRemoved={load}
                label={`${formatDate(`${x.date}T12:00:00+05:30`)}: ${
                  x.kind === "blocked" ? "unavailable" : "extra hours"
                }`}
                detail={
                  x.start_time
                    ? `${shortTime(x.start_time)} to ${shortTime(x.end_time)}`
                    : "All day"
                }
              />
            ))}
          </ul>
        )}
        <AddException onAdded={load} />
      </Card>
    </div>
  );
}

function RemovableRow({
  url,
  label,
  detail,
  onRemoved,
}: {
  url: string;
  label: string;
  detail: string;
  onRemoved: () => Promise<void>;
}) {
  const { busy, error, run } = useSubmit();
  async function remove() {
    const ok = await run(() => api(url, { method: "DELETE" }).then(() => true));
    if (ok) await onRemoved();
  }
  return (
    <li className="flex flex-wrap items-center gap-3 py-3">
      <div className="flex-1">
        <p className="font-semibold text-navy-800">{label}</p>
        <p className="text-sm text-navy-600">{detail}</p>
        {error && <p className="text-sm text-error-700">{error}</p>}
      </div>
      <Button variant="quiet" onClick={remove} busy={busy}>
        Remove<span className="sr-only"> {label}</span>
      </Button>
    </li>
  );
}

function AddRule({ onAdded }: { onAdded: () => Promise<void> }) {
  const { busy, error, fields, run } = useSubmit();
  const [form, setForm] = useState({
    weekday: 0,
    start_time: "10:00",
    end_time: "13:00",
    offers_video: true,
    offers_chat: true,
  });

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const ok = await run(() =>
      api("/doctor/availability/rules/", { method: "POST", body: form }).then(() => true),
    );
    if (ok) await onAdded();
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4 rounded-xl bg-offwhite p-4" noValidate>
      <h3 className="font-semibold text-navy-800">Add a weekly window</h3>
      {error && <Notice tone="error">{error}</Notice>}
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Day" errors={fields.weekday}>
          {(p) => (
            <select
              {...p}
              value={form.weekday}
              onChange={(e) => setForm({ ...form, weekday: Number(e.target.value) })}
            >
              {WEEKDAYS.map((d, i) => (
                <option key={d} value={i}>
                  {d}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="From" errors={fields.start_time}>
          {(p) => (
            <input
              {...p}
              type="time"
              step={3600}
              value={form.start_time}
              onChange={(e) => setForm({ ...form, start_time: e.target.value })}
            />
          )}
        </Field>
        <Field label="Until" errors={fields.end_time}>
          {(p) => (
            <input
              {...p}
              type="time"
              step={3600}
              value={form.end_time}
              onChange={(e) => setForm({ ...form, end_time: e.target.value })}
            />
          )}
        </Field>
      </div>
      <div className="flex flex-wrap gap-6">
        <Checkbox
          label="Video sessions"
          checked={form.offers_video}
          onChange={(v) => setForm({ ...form, offers_video: v })}
        />
        <Checkbox
          label="Chat sessions"
          checked={form.offers_chat}
          onChange={(v) => setForm({ ...form, offers_chat: v })}
        />
      </div>
      <Button type="submit" busy={busy}>
        Add window
      </Button>
    </form>
  );
}

function AddException({ onAdded }: { onAdded: () => Promise<void> }) {
  const { busy, error, fields, run } = useSubmit();
  const [form, setForm] = useState({
    date: "",
    kind: "blocked" as "blocked" | "extra",
    allDay: true,
    start_time: "10:00",
    end_time: "12:00",
    offers_video: true,
    offers_chat: true,
  });
  const allDay = form.kind === "blocked" && form.allDay;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const body = {
      date: form.date,
      kind: form.kind,
      start_time: allDay ? null : form.start_time,
      end_time: allDay ? null : form.end_time,
      offers_video: form.offers_video,
      offers_chat: form.offers_chat,
    };
    const ok = await run(() =>
      api("/doctor/availability/exceptions/", { method: "POST", body }).then(() => true),
    );
    if (ok) await onAdded();
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4 rounded-xl bg-offwhite p-4" noValidate>
      <h3 className="font-semibold text-navy-800">Add a day off or extra hours</h3>
      {error && <Notice tone="error">{error}</Notice>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Date" errors={fields.date}>
          {(p) => (
            <input
              {...p}
              type="date"
              value={form.date}
              onChange={(e) => setForm({ ...form, date: e.target.value })}
            />
          )}
        </Field>
        <Field label="Type" errors={fields.kind}>
          {(p) => (
            <select
              {...p}
              value={form.kind}
              onChange={(e) => setForm({ ...form, kind: e.target.value as "blocked" | "extra" })}
            >
              <option value="blocked">I&apos;m unavailable</option>
              <option value="extra">Extra hours</option>
            </select>
          )}
        </Field>
      </div>
      {form.kind === "blocked" && (
        <Checkbox
          label="The whole day"
          checked={form.allDay}
          onChange={(v) => setForm({ ...form, allDay: v })}
        />
      )}
      {!allDay && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="From" errors={fields.start_time}>
            {(p) => (
              <input
                {...p}
                type="time"
                step={3600}
                value={form.start_time}
                onChange={(e) => setForm({ ...form, start_time: e.target.value })}
              />
            )}
          </Field>
          <Field label="Until" errors={fields.end_time}>
            {(p) => (
              <input
                {...p}
                type="time"
                step={3600}
                value={form.end_time}
                onChange={(e) => setForm({ ...form, end_time: e.target.value })}
              />
            )}
          </Field>
        </div>
      )}
      {form.kind === "extra" && (
        <div className="flex flex-wrap gap-6">
          <Checkbox
            label="Video sessions"
            checked={form.offers_video}
            onChange={(v) => setForm({ ...form, offers_video: v })}
          />
          <Checkbox
            label="Chat sessions"
            checked={form.offers_chat}
            onChange={(v) => setForm({ ...form, offers_chat: v })}
          />
        </div>
      )}
      <Button type="submit" busy={busy}>
        Add
      </Button>
    </form>
  );
}
