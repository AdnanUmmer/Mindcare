"use client";

import { useEffect, useState } from "react";

import { ChoiceList } from "@/components/choice-list";
import { CrisisBanner } from "@/components/crisis";
import { DoctorCard } from "@/components/doctor-card";
import { RequireRole } from "@/components/guard";
import { Button, Card, Field, Loading, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { istDateKey, toPaise } from "@/lib/format";
import { GENDER_LABELS } from "@/lib/labels";
import type {
  ClientProfile,
  GenderPreference,
  LanguageAlert,
  SearchResponse,
  SessionType,
} from "@/lib/types";
import { useCatalog } from "@/lib/use-catalog";
import { useSubmit } from "@/lib/use-submit";

export function Search() {
  return <RequireRole roles={["client"]}>{() => <SearchInner />}</RequireRole>;
}

interface Filters {
  languages: string[];
  specialty: string;
  gender: GenderPreference;
  session_type: SessionType;
  max_fee: string;
  available_on: string;
}

/** Builds the POST body. Filters travel in the body so they never appear in URLs or logs. */
export function searchBody(f: Filters) {
  const body: Record<string, unknown> = { languages: f.languages, session_type: f.session_type };
  if (f.specialty) body.specialty = f.specialty;
  if (f.gender !== "any") body.gender = f.gender;
  const fee = toPaise(f.max_fee);
  if (fee !== null && !Number.isNaN(fee)) body.max_fee_paise = fee;
  if (f.available_on) body.available_on = f.available_on;
  return body;
}

function SearchInner() {
  const catalog = useCatalog();
  const [filters, setFilters] = useState<Filters | null>(null);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [alertsSet, setAlertsSet] = useState<string[]>([]);
  const search = useSubmit();
  const notify = useSubmit();

  useEffect(() => {
    api<ClientProfile>("/client/profile/")
      .then((p) => {
        const initial: Filters = {
          languages: p.preferred_languages,
          specialty: "",
          gender: p.gender_preference,
          session_type: "video",
          max_fee: "",
          available_on: "",
        };
        setFilters(initial);
        if (p.preferred_languages.length) void runSearch(initial);
      })
      .catch(() =>
        setFilters({
          languages: [],
          specialty: "",
          gender: "any",
          session_type: "video",
          max_fee: "",
          available_on: "",
        }),
      );
    api<LanguageAlert[]>("/client/language-alerts/")
      .then((alerts) => setAlertsSet(alerts.filter((a) => !a.matched_at).map((a) => a.language)))
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function runSearch(f: Filters) {
    const res = await search.run(() =>
      api<SearchResponse>("/doctors/search/", { method: "POST", body: searchBody(f) }),
    );
    if (res) setResult(res);
  }

  async function notifyMe(codes: string[]) {
    for (const language of codes) {
      const ok = await notify.run(() =>
        api("/client/language-alerts/", { method: "POST", body: { language } }),
      );
      if (ok === undefined) return;
    }
    setAlertsSet((s) => [...new Set([...s, ...codes])]);
  }

  if (!filters) return <Loading />;
  const set = <K extends keyof Filters>(key: K, value: Filters[K]) =>
    setFilters({ ...filters, [key]: value });
  const today = istDateKey(new Date());
  const pendingNotify = result?.can_notify_languages.filter((c) => !alertsSet.includes(c)) ?? [];

  return (
    <div className="space-y-8">
      <PageTitle
        title="Find a doctor"
        intro="We only show doctors who can hold the session in a language you choose."
      />
      <CrisisBanner />

      <Card>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runSearch(filters);
          }}
          className="space-y-6"
          noValidate
        >
          <ChoiceList
            legend="Session language"
            options={catalog.languages.map((l) => ({ value: l.code, label: l.name }))}
            value={filters.languages}
            onChange={(v) => set("languages", v)}
            errors={search.fields.languages}
          />
          <div className="grid gap-5 sm:grid-cols-3">
            <Field label="Session type" errors={search.fields.session_type}>
              {(p) => (
                <select
                  {...p}
                  value={filters.session_type}
                  onChange={(e) => set("session_type", e.target.value as SessionType)}
                >
                  <option value="video">Video</option>
                  <option value="chat">Chat</option>
                </select>
              )}
            </Field>
            <Field label="Doctor's gender" errors={search.fields.gender}>
              {(p) => (
                <select
                  {...p}
                  value={filters.gender}
                  onChange={(e) => set("gender", e.target.value as GenderPreference)}
                >
                  {Object.entries(GENDER_LABELS).map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field label="Area of support" errors={search.fields.specialty}>
              {(p) => (
                <select
                  {...p}
                  value={filters.specialty}
                  onChange={(e) => set("specialty", e.target.value)}
                >
                  <option value="">Any</option>
                  {catalog.specialties.map((s) => (
                    <option key={s.slug} value={s.slug}>
                      {s.name}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field label="Up to (₹ per session)" errors={search.fields.max_fee_paise}>
              {(p) => (
                <input
                  {...p}
                  inputMode="numeric"
                  value={filters.max_fee}
                  onChange={(e) => set("max_fee", e.target.value)}
                />
              )}
            </Field>
            <Field label="Free on" errors={search.fields.available_on}>
              {(p) => (
                <input
                  {...p}
                  type="date"
                  min={today}
                  value={filters.available_on}
                  onChange={(e) => set("available_on", e.target.value)}
                />
              )}
            </Field>
          </div>
          <Button type="submit" busy={search.busy}>
            Search
          </Button>
        </form>
      </Card>

      {search.error && !search.fields.languages && <Notice tone="error">{search.error}</Notice>}

      {result && (
        <section aria-labelledby="results-heading" className="space-y-4">
          <h2 id="results-heading" className="text-lg font-semibold text-navy-900">
            {result.results.length === 1 ? "1 doctor" : `${result.results.length} doctors`}
          </h2>
          {result.message && (
            <Notice>
              <p>{result.message}</p>
              {pendingNotify.length > 0 && (
                <Button
                  variant="secondary"
                  className="mt-3"
                  busy={notify.busy}
                  onClick={() => notifyMe(pendingNotify)}
                >
                  Let me know when one joins
                </Button>
              )}
              {result.can_notify_languages.length > 0 && pendingNotify.length === 0 && (
                <p className="mt-2 font-semibold">We&apos;ll let you know when one joins.</p>
              )}
              {notify.error && <p className="mt-2 text-error-700">{notify.error}</p>}
            </Notice>
          )}
          <ul className="space-y-4">
            {result.results.map((d) => (
              <DoctorCard
                key={d.id}
                doctor={d}
                sessionType={filters.session_type}
                languageName={catalog.languageName}
                specialtyName={catalog.specialtyName}
              />
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
