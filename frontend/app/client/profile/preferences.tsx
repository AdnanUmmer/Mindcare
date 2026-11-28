"use client";

import { useEffect, useState } from "react";

import { ChoiceList } from "@/components/choice-list";
import { RequireRole } from "@/components/guard";
import { Button, ButtonLink, Card, Field, Loading, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { GENDER_LABELS } from "@/lib/labels";
import type { ClientProfile, GenderPreference, LanguageAlert, Me } from "@/lib/types";
import { useCatalog } from "@/lib/use-catalog";
import { useSubmit } from "@/lib/use-submit";

export function Preferences() {
  return <RequireRole roles={["client"]}>{(me) => <PreferencesInner me={me} />}</RequireRole>;
}

function PreferencesInner({ me }: { me: Me }) {
  const catalog = useCatalog();
  const [profile, setProfile] = useState<ClientProfile | null>(null);
  const [alerts, setAlerts] = useState<LanguageAlert[]>([]);
  const [saved, setSaved] = useState(false);
  const { busy, error, fields, run } = useSubmit();

  useEffect(() => {
    void api<ClientProfile>("/client/profile/").then(setProfile);
    void api<LanguageAlert[]>("/client/language-alerts/").then(setAlerts);
  }, []);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!profile) return;
    const updated = await run(() =>
      api<ClientProfile>("/client/profile/", {
        method: "PATCH",
        body: {
          preferred_languages: profile.preferred_languages,
          gender_preference: profile.gender_preference,
        },
      }),
    );
    if (updated) {
      setProfile(updated);
      setSaved(true);
    }
  }

  async function removeAlert(id: string) {
    await api(`/client/language-alerts/${id}/`, { method: "DELETE" });
    setAlerts((a) => a.filter((x) => x.id !== id));
  }

  if (!profile) return <Loading />;

  return (
    <div className="space-y-8">
      <PageTitle title="Preferences" intro="These are used as your default search filters." />
      <Card>
        <form onSubmit={onSubmit} className="space-y-6" noValidate>
          {error && <Notice tone="error">{error}</Notice>}
          {saved && <Notice tone="success">Saved.</Notice>}
          <ChoiceList
            legend="Languages you'd like your sessions in"
            options={catalog.languages.map((l) => ({ value: l.code, label: l.name }))}
            value={profile.preferred_languages}
            onChange={(v) => {
              setSaved(false);
              setProfile({ ...profile, preferred_languages: v });
            }}
            errors={fields.preferred_languages}
          />
          <Field label="Doctor's gender" errors={fields.gender_preference}>
            {(p) => (
              <select
                {...p}
                value={profile.gender_preference}
                onChange={(e) => {
                  setSaved(false);
                  setProfile({ ...profile, gender_preference: e.target.value as GenderPreference });
                }}
              >
                {Object.entries(GENDER_LABELS).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Button type="submit" busy={busy}>
            Save preferences
          </Button>
        </form>
      </Card>

      {alerts.length > 0 && (
        <Card className="space-y-3">
          <h2 className="text-lg font-semibold text-navy-900">Language alerts</h2>
          <ul className="divide-y divide-line">
            {alerts.map((a) => (
              <li key={a.id} className="flex items-center justify-between py-3">
                <span className="text-navy-800">
                  {catalog.languageName(a.language)}
                  {a.matched_at && " (a doctor has joined)"}
                </span>
                <Button variant="quiet" onClick={() => removeAlert(a.id)}>
                  Remove
                  <span className="sr-only"> alert for {catalog.languageName(a.language)}</span>
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card className="space-y-3">
        <h2 className="text-lg font-semibold text-navy-900">Two-step sign-in</h2>
        <p className="text-navy-800">
          {me.mfa_enrolled
            ? "Two-step sign-in is on."
            : "Add a code from your phone when you log in, so no one else can get into your account."}
        </p>
        <ButtonLink href="/mfa/setup" variant="secondary">
          {me.mfa_enrolled ? "Set up a new authenticator" : "Turn on two-step sign-in"}
        </ButtonLink>
      </Card>
    </div>
  );
}
