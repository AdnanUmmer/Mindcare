/**
 * The public doctor directory: filters, the search request, and helpers shared by the
 * landing page, the doctor list and doctor profiles.
 *
 * Filters travel between pages in sessionStorage, never in the URL: an area of support
 * (say, "Depression") hints at someone's health, and URLs end up in history, logs and
 * proxies.
 */

import { istDateKey } from "./format";
import type { PublicDoctor, SessionType } from "./types";

export type SessionChoice = SessionType | "any";
export type SortChoice = "soonest" | "rating" | "price_low" | "price_high";

export interface Filters {
  languages: string[];
  specialty: string;
  gender: "any" | "female" | "male";
  session_type: SessionChoice;
  max_fee: string; // rupees, as typed
  available_on: string; // YYYY-MM-DD or ""
  sort: SortChoice;
}

export const EMPTY_FILTERS: Filters = {
  languages: [],
  specialty: "",
  gender: "any",
  session_type: "any",
  max_fee: "",
  available_on: "",
  sort: "soonest",
};

export const SORT_LABELS: Record<SortChoice, string> = {
  soonest: "Soonest available",
  rating: "Highest rated",
  price_low: "Price: low to high",
  price_high: "Price: high to low",
};

/** The search request body: only the filters that are set, the fee in paise. */
export function searchBody(f: Filters): Record<string, unknown> {
  const body: Record<string, unknown> = { session_type: f.session_type, sort: f.sort };
  if (f.languages.length) body.languages = f.languages;
  if (f.specialty) body.specialty = f.specialty;
  if (f.gender !== "any") body.gender = f.gender;
  const fee = Number(f.max_fee);
  if (f.max_fee.trim() && Number.isFinite(fee) && fee >= 0) {
    body.max_fee_paise = Math.round(fee * 100);
  }
  if (f.available_on) body.available_on = f.available_on;
  return body;
}

const KEY = "mindcare.directory.filters";

export function saveFilters(f: Partial<Filters>): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ ...EMPTY_FILTERS, ...f }));
  } catch {
    /* private browsing: filters just don't carry over */
  }
}

export function loadFilters(): Filters {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (raw) return { ...EMPTY_FILTERS, ...(JSON.parse(raw) as Partial<Filters>) };
  } catch {
    /* fall through */
  }
  return EMPTY_FILTERS;
}

/** Group ISO slot times by their India calendar date. */
export function groupByDay(slots: string[]): [string, string[]][] {
  const days = new Map<string, string[]>();
  for (const s of slots) {
    const key = istDateKey(s);
    days.set(key, [...(days.get(key) ?? []), s]);
  }
  return [...days.entries()];
}

/** The lowest fee the doctor charges, and for which session type. */
export function lowestFee(d: PublicDoctor): { paise: number; type: SessionType } | null {
  const fees: { paise: number; type: SessionType }[] = [];
  if (d.fee_video_paise !== null) fees.push({ paise: d.fee_video_paise, type: "video" });
  if (d.fee_chat_paise !== null) fees.push({ paise: d.fee_chat_paise, type: "chat" });
  return fees.sort((a, b) => a.paise - b.paise)[0] ?? null;
}

/** "Today, 4:00 pm" / "Tomorrow, 10:00 am" / "Mon 7 Dec, 11:00 am" (India time). */
export function friendlyWhen(iso: string, now: Date = new Date()): string {
  const day = istDateKey(iso);
  const today = istDateKey(now);
  const tomorrow = istDateKey(new Date(now.getTime() + 86_400_000));
  const time = new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "numeric",
    minute: "2-digit",
  })
    .format(new Date(iso))
    .toLowerCase();
  if (day === today) return `Today, ${time}`;
  if (day === tomorrow) return `Tomorrow, ${time}`;
  const date = new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    weekday: "short",
    day: "numeric",
    month: "short",
  }).format(new Date(iso));
  return `${date}, ${time}`;
}

/** Where to continue a booking after signing in or signing up. */
export function bookingReturnPath(doctorId: string, type: SessionType, startAt: string): string {
  const q = new URLSearchParams({ type, at: startAt });
  return `/doctors/${doctorId}?${q}`;
}
