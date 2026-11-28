"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { CrisisBanner } from "@/components/crisis";
import { DoctorCard } from "@/components/doctor-card";
import { Button, Notice } from "@/components/ui";
import { api } from "@/lib/api";
import {
  EMPTY_FILTERS,
  type Filters,
  loadFilters,
  saveFilters,
  searchBody,
  SORT_LABELS,
  type SortChoice,
} from "@/lib/directory";
import { istDateKey } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { SearchResponse } from "@/lib/types";
import { useCatalog } from "@/lib/use-catalog";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

import { MatchQuiz } from "./match-quiz";

const BUDGETS = [
  { label: "Any budget", value: "" },
  { label: "Up to ₹500", value: "500" },
  { label: "Up to ₹800", value: "800" },
  { label: "Up to ₹1,200", value: "1200" },
];

export function Browse() {
  const catalog = useCatalog();
  const { me } = useSession();
  // Filters start from what the landing page or quiz left behind (session storage).
  // null until the saved filters have been read in the browser.
  const [saved, setFilters] = useState<Filters | null>(null);
  const filters = saved ?? EMPTY_FILTERS;
  const [matched, setMatched] = useState(false);
  const [quizOpen, setQuizOpen] = useState(false);
  const [showFilters, setShowFilters] = useState(false);

  useEffect(() => {
    // Read once on mount: session storage doesn't exist during server rendering, so this
    // can't be a useState initialiser without a hydration mismatch.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setFilters(loadFilters());
  }, []);

  const update = (patch: Partial<Filters>) => {
    setMatched(false);
    setFilters((f) => {
      const next = { ...(f ?? EMPTY_FILTERS), ...patch };
      saveFilters(next);
      return next;
    });
  };

  const fetcher = useCallback(
    () =>
      saved
        ? api<SearchResponse>("/doctors/search/", { method: "POST", body: searchBody(saved) })
        : new Promise<SearchResponse>(() => {}), // wait until saved filters are read
    [saved],
  );
  const { data, error, reload } = useLoad(fetcher, "We couldn't load doctors.");
  const results = data?.results ?? null;
  const activeCount =
    filters.languages.length +
    Number(Boolean(filters.specialty)) +
    Number(filters.gender !== "any") +
    Number(filters.session_type !== "any") +
    Number(Boolean(filters.max_fee)) +
    Number(Boolean(filters.available_on));

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight text-navy-900 sm:text-4xl">
            Find your doctor
          </h1>
          <p className="mt-2 max-w-xl text-navy-600">
            Every doctor here is verified by our team. Browse freely; you only need an account when
            you book.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setQuizOpen(true)}
          className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-teal-800 shadow-sm ring-1 ring-teal-700/30 hover:bg-teal-100"
        >
          <span aria-hidden>✨</span> Help me choose
        </button>
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[280px_1fr]">
        <aside aria-label="Filters" className="lg:sticky lg:top-24 lg:self-start">
          <button
            type="button"
            className="mb-3 w-full rounded-xl border border-line bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 lg:hidden"
            aria-expanded={showFilters}
            onClick={() => setShowFilters((s) => !s)}
          >
            {showFilters ? "Hide filters" : `Filters${activeCount ? ` (${activeCount})` : ""}`}
          </button>
          <div
            className={`${showFilters ? "block" : "hidden"} space-y-6 rounded-3xl border border-line bg-white p-5 lg:block`}
          >
            <FilterGroup title="Session language">
              <div className="flex flex-wrap gap-2">
                {catalog.languages.map((l) => {
                  const on = filters.languages.includes(l.code);
                  return (
                    <button
                      key={l.code}
                      type="button"
                      aria-pressed={on}
                      onClick={() =>
                        update({
                          languages: on
                            ? filters.languages.filter((c) => c !== l.code)
                            : [...filters.languages, l.code],
                        })
                      }
                      className={`rounded-full px-3 py-1.5 text-sm ${
                        on
                          ? "bg-teal-700 font-semibold text-white"
                          : "bg-offwhite text-navy-800 ring-1 ring-line hover:ring-teal-700/40"
                      }`}
                    >
                      {l.name}
                    </button>
                  );
                })}
              </div>
            </FilterGroup>

            <FilterGroup title="Area of support">
              <select
                aria-label="Area of support"
                className="w-full rounded-xl border border-line px-3 py-2 text-sm"
                value={filters.specialty}
                onChange={(e) => update({ specialty: e.target.value })}
              >
                <option value="">Any</option>
                {catalog.specialties.map((s) => (
                  <option key={s.slug} value={s.slug}>
                    {s.name}
                  </option>
                ))}
              </select>
            </FilterGroup>

            <FilterGroup title="Session type">
              <Segmented
                label="Session type"
                value={filters.session_type}
                options={[
                  ["any", "Either"],
                  ["video", "Video"],
                  ["chat", "Chat"],
                ]}
                onChange={(v) => update({ session_type: v as Filters["session_type"] })}
              />
            </FilterGroup>

            <FilterGroup title="Doctor's gender">
              <Segmented
                label="Doctor's gender"
                value={filters.gender}
                options={[
                  ["any", "Any"],
                  ["female", "Female"],
                  ["male", "Male"],
                ]}
                onChange={(v) => update({ gender: v as Filters["gender"] })}
              />
            </FilterGroup>

            <FilterGroup title="Budget per session">
              <div className="grid grid-cols-2 gap-2">
                {BUDGETS.map((b) => (
                  <button
                    key={b.label}
                    type="button"
                    aria-pressed={filters.max_fee === b.value}
                    onClick={() => update({ max_fee: b.value })}
                    className={`rounded-xl px-2 py-2 text-xs ${
                      filters.max_fee === b.value
                        ? "bg-teal-700 font-semibold text-white"
                        : "bg-offwhite text-navy-800 ring-1 ring-line"
                    }`}
                  >
                    {b.label}
                  </button>
                ))}
              </div>
            </FilterGroup>

            <FilterGroup title="Free on a day">
              <input
                type="date"
                aria-label="Free on a day"
                min={istDateKey(new Date())}
                className="w-full rounded-xl border border-line px-3 py-2 text-sm"
                value={filters.available_on}
                onChange={(e) => update({ available_on: e.target.value })}
              />
            </FilterGroup>

            {activeCount > 0 && (
              <button
                type="button"
                onClick={() => update({ ...EMPTY_FILTERS, sort: filters.sort })}
                className="text-sm font-semibold text-teal-800 underline"
              >
                Clear all filters
              </button>
            )}
          </div>
        </aside>

        <div className="min-w-0 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-navy-600" aria-live="polite">
              {results === null
                ? error
                  ? ""
                  : "Finding doctors…"
                : `${results.length} ${results.length === 1 ? "doctor" : "doctors"}${
                    matched ? " matched to your answers" : ""
                  }`}
            </p>
            <label className="flex items-center gap-2 text-sm text-navy-800">
              Sort by
              <select
                className="rounded-xl border border-line bg-white px-3 py-2 text-sm"
                value={filters.sort}
                onChange={(e) => update({ sort: e.target.value as SortChoice })}
              >
                {Object.entries(SORT_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {error && (
            <Notice tone="error">
              <p>{error}</p>
              <Button variant="secondary" className="mt-2" onClick={() => void reload()}>
                Try again
              </Button>
            </Notice>
          )}
          {data?.message && (
            <Notice>
              <p>{data.message}</p>
              {data.can_notify_languages.length > 0 && (
                <LanguageAlertButton
                  languages={data.can_notify_languages}
                  signedInClient={me?.role === "client"}
                />
              )}
            </Notice>
          )}

          {results === null && !error ? (
            <ul className="space-y-5">
              {[0, 1, 2].map((i) => (
                <li key={i} className="h-48 animate-pulse rounded-3xl bg-white" />
              ))}
            </ul>
          ) : (
            <ul className="space-y-6">
              {(results ?? []).map((d, i) => (
                <DoctorCard
                  key={d.id}
                  doctor={d}
                  languageName={catalog.languageName}
                  specialtyName={catalog.specialtyName}
                  highlight={matched && i === 0 ? "Best match for you" : undefined}
                />
              ))}
            </ul>
          )}

          <CrisisBanner />
        </div>
      </div>

      {quizOpen && (
        <MatchQuiz
          languages={catalog.languages}
          specialties={catalog.specialties}
          onClose={() => setQuizOpen(false)}
          onDone={(answers) => {
            setQuizOpen(false);
            update({ ...EMPTY_FILTERS, ...answers, sort: "rating" });
            setMatched(true);
          }}
        />
      )}
    </div>
  );
}

/** "Tell me when a doctor who speaks this language joins" (PRD §4). */
function LanguageAlertButton({
  languages,
  signedInClient,
}: {
  languages: string[];
  signedInClient: boolean;
}) {
  const { busy, error, run } = useSubmit();
  const [done, setDone] = useState(false);
  if (!signedInClient) {
    return (
      <p className="mt-2">
        <Link href="/register/client?next=/doctors" className="font-semibold underline">
          Create a free account
        </Link>{" "}
        and we&apos;ll tell you when one joins.
      </p>
    );
  }
  if (done) return <p className="mt-2 font-semibold">We&apos;ll let you know when one joins.</p>;
  async function ask() {
    const ok = await run(() =>
      Promise.all(
        languages.map((language) =>
          api("/client/language-alerts/", { method: "POST", body: { language } }),
        ),
      ),
    );
    if (ok !== undefined) setDone(true);
  }
  return (
    <div className="mt-2 space-y-2">
      {error && <p className="text-error-700">{error}</p>}
      <Button variant="secondary" busy={busy} onClick={ask}>
        Let me know when one joins
      </Button>
    </div>
  );
}

function FilterGroup({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-semibold text-navy-900">{title}</legend>
      {children}
    </fieldset>
  );
}

function Segmented({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: [string, string][];
  onChange: (v: string) => void;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className="grid grid-cols-3 rounded-xl bg-offwhite p-1 ring-1 ring-line"
    >
      {options.map(([v, text]) => (
        <button
          key={v}
          type="button"
          aria-pressed={value === v}
          onClick={() => onChange(v)}
          className={`rounded-lg py-1.5 text-sm ${
            value === v ? "bg-white font-semibold text-teal-800 shadow-sm" : "text-navy-600"
          }`}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
