"use client";

import { formatDateTime, formatTime, istDateKey } from "@/lib/format";

// Date keys are "YYYY-MM-DD" in India time. Arithmetic is done on UTC midnights so the
// browser's own time zone never shifts a day.

function keyToUtc(key: string): Date {
  return new Date(`${key}T00:00:00Z`);
}

function utcToKey(d: Date): string {
  return d.toISOString().slice(0, 10);
}

export function addDays(key: string, days: number): string {
  const d = keyToUtc(key);
  d.setUTCDate(d.getUTCDate() + days);
  return utcToKey(d);
}

/** "YYYY-MM" of a date key. */
export function monthOf(key: string): string {
  return key.slice(0, 7);
}

export function addMonths(month: string, n: number): string {
  const d = new Date(`${month}-01T00:00:00Z`);
  d.setUTCMonth(d.getUTCMonth() + n);
  return utcToKey(d).slice(0, 7);
}

/** The month's days as date keys, padded with nulls so weeks start on Monday. */
export function monthGrid(month: string): (string | null)[] {
  const first = new Date(`${month}-01T00:00:00Z`);
  const lead = (first.getUTCDay() + 6) % 7; // Monday = 0
  const cells: (string | null)[] = Array.from({ length: lead }, () => null);
  for (let d = new Date(first); utcToKey(d).startsWith(month); d.setUTCDate(d.getUTCDate() + 1)) {
    cells.push(utcToKey(d));
  }
  while (cells.length % 7) cells.push(null);
  return cells;
}

/** Free and taken times of one day, in order. */
export function dayTimes(
  day: string | null,
  free: string[],
  taken: string[],
): { at: string; free: boolean }[] {
  if (!day) return [];
  return [
    ...free.filter((t) => istDateKey(t) === day).map((at) => ({ at, free: true })),
    ...taken.filter((t) => istDateKey(t) === day).map((at) => ({ at, free: false })),
  ].sort((a, b) => a.at.localeCompare(b.at));
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function monthTitle(month: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${month}-01T00:00:00Z`));
}

/**
 * A month calendar (days with free times are clickable) and the chosen day's times:
 * free ones selectable, booked ones shown but greyed out and not clickable.
 */
export function SlotCalendar({
  free,
  taken,
  today,
  lastDay,
  month,
  onMonth,
  day,
  onDay,
  chosen,
  onChoose,
}: {
  free: string[];
  taken: string[];
  today: string;
  lastDay: string;
  month: string;
  onMonth: (month: string) => void;
  day: string | null;
  onDay: (day: string) => void;
  chosen: string | null;
  onChoose: (at: string) => void;
}) {
  const freeCount = new Map<string, number>();
  for (const t of free) {
    const k = istDateKey(t);
    freeCount.set(k, (freeCount.get(k) ?? 0) + 1);
  }
  const canBack = month > monthOf(today);
  const canForward = month < monthOf(lastDay);
  const times = dayTimes(day, free, taken);

  return (
    <div className="space-y-5">
      <div>
        <div className="mb-2 flex items-center justify-between">
          <button
            type="button"
            onClick={() => onMonth(addMonths(month, -1))}
            disabled={!canBack}
            aria-label="Previous month"
            className="rounded-lg px-2 py-1 text-teal-800 hover:bg-teal-100 disabled:invisible"
          >
            ‹
          </button>
          <p className="text-sm font-semibold text-navy-900" aria-live="polite">
            {monthTitle(month)}
          </p>
          <button
            type="button"
            onClick={() => onMonth(addMonths(month, 1))}
            disabled={!canForward}
            aria-label="Next month"
            className="rounded-lg px-2 py-1 text-teal-800 hover:bg-teal-100 disabled:invisible"
          >
            ›
          </button>
        </div>
        <div role="grid" aria-label="Choose a day" className="grid grid-cols-7 gap-1 text-center">
          {WEEKDAYS.map((w) => (
            <span
              key={w}
              role="columnheader"
              className="py-1 text-[11px] font-semibold text-navy-600"
            >
              {w}
            </span>
          ))}
          {monthGrid(month).map((key, i) => {
            if (!key) return <span key={`pad-${i}`} />;
            const count = freeCount.get(key) ?? 0;
            const inRange = key >= today && key <= lastDay;
            const open = inRange && count > 0;
            const on = key === day;
            const label = new Intl.DateTimeFormat("en-IN", {
              weekday: "long",
              day: "numeric",
              month: "long",
              timeZone: "UTC",
            }).format(keyToUtc(key));
            return (
              <button
                key={key}
                type="button"
                disabled={!open}
                aria-pressed={on}
                aria-label={`${label}: ${open ? `${count} free` : "no free times"}`}
                onClick={() => onDay(key)}
                className={`relative flex h-10 flex-col items-center justify-center rounded-xl text-sm ${
                  on
                    ? "bg-teal-700 font-semibold text-white"
                    : open
                      ? "font-semibold text-navy-900 ring-1 ring-teal-700/30 hover:bg-teal-100"
                      : "cursor-not-allowed text-navy-600/40"
                }`}
              >
                {Number(key.slice(8))}
                {open && !on && (
                  <span
                    aria-hidden
                    className="absolute bottom-1 h-1 w-1 rounded-full bg-mint-700"
                  />
                )}
              </button>
            );
          })}
        </div>
        <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-navy-600">
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-mint-700" /> Has free times
          </span>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="h-3 w-3 rounded bg-offwhite ring-1 ring-line" /> Booked
          </span>
        </p>
      </div>

      <div>
        <p className="mb-2 text-sm font-semibold text-navy-900">
          {day ? "Choose a time (India time)" : "Choose a day to see times"}
        </p>
        {day && (
          <ul className="grid grid-cols-3 gap-2">
            {times.map((t) => {
              const on = t.at === chosen;
              return (
                <li key={t.at}>
                  <button
                    type="button"
                    disabled={!t.free}
                    aria-pressed={t.free ? on : undefined}
                    aria-label={`${formatDateTime(t.at)}${t.free ? "" : ", booked"}`}
                    onClick={() => onChoose(t.at)}
                    className={`w-full rounded-xl py-2 text-sm ${
                      on
                        ? "bg-teal-700 font-semibold text-white"
                        : t.free
                          ? "bg-white text-navy-800 ring-1 ring-teal-700/40 hover:bg-teal-100"
                          : "cursor-not-allowed bg-offwhite text-navy-600/50 line-through"
                    }`}
                  >
                    {formatTime(t.at)}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
