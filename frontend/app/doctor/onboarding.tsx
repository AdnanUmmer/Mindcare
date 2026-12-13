"use client";

import { useCallback, useState } from "react";

import { ChoiceList } from "@/components/choice-list";
import { RequireRole } from "@/components/guard";
import { Button, Card, Field, Loading, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatDate, paiseToInput, toPaise } from "@/lib/format";
import {
  ALLOWED_BODIES,
  BODY_LABELS,
  GENDER_LABELS,
  MISSING_LABELS,
  PRACTITIONER_LABELS,
  REGISTRATION_REQUIRED,
  STATUS_LABELS,
} from "@/lib/labels";
import { useCatalog } from "@/lib/use-catalog";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";
import type {
  DoctorDocument,
  DoctorProfile,
  Gender,
  PractitionerType,
  RegistrationBody,
  VerificationStatus,
} from "@/lib/types";

import { Documents } from "./documents";
import { DoctorOverview } from "./overview";

export function Onboarding() {
  return <RequireRole roles={["doctor"]}>{() => <OnboardingInner />}</RequireRole>;
}

const STATUS_TONE: Record<VerificationStatus, "info" | "success" | "warn" | "error"> = {
  draft: "info",
  submitted: "info",
  reupload_requested: "warn",
  approved: "success",
  rejected: "error",
  suspended: "warn",
};

function OnboardingInner() {
  const fetcher = useCallback(
    () =>
      Promise.all([
        api<DoctorProfile>("/doctor/profile/"),
        api<DoctorDocument[]>("/doctor/documents/"),
      ]),
    [],
  );
  const {
    data,
    error: loadError,
    reload: load,
    setData,
  } = useLoad(fetcher, "We couldn't load your profile.");

  if (loadError) return <Notice tone="error">{loadError}</Notice>;
  if (!data) return <Loading />;
  const [profile, documents] = data;
  const setProfile = (p: DoctorProfile) => setData([p, documents]);

  const status = profile.verification_status;
  const fullyEditable = status === "draft" || status === "reupload_requested";

  return (
    <div className="space-y-8">
      <PageTitle
        title={status === "approved" ? "Your practice" : "Your profile"}
        intro="Clients see your name, qualification, languages, specialties, fees and bio. They never see your email or phone number."
      />
      {status === "approved" && <DoctorOverview />}
      <StatusCard profile={profile} />
      <ProfileForm profile={profile} onSaved={setProfile} />
      <Documents
        practitionerType={profile.practitioner_type}
        documents={documents}
        editable={fullyEditable}
        signatureEditable={fullyEditable || status === "approved"}
        onChange={load}
      />
      {fullyEditable && <SubmitCard onSubmitted={setProfile} />}
    </div>
  );
}

function StatusCard({ profile }: { profile: DoctorProfile }) {
  const status = profile.verification_status;
  const latest = profile.events.at(-1);
  const message: Record<VerificationStatus, string> = {
    draft: "Fill in your details and upload your documents, then submit them for review.",
    submitted:
      "Thanks. Our team is checking your registration and documents. You can't edit your profile while it's being reviewed.",
    reupload_requested:
      "Our team asked for some changes. Update your details or documents and submit again.",
    approved:
      "You're verified. Set your availability so clients can find you. Your credentials are locked; contact support to change them.",
    rejected:
      "Your application wasn't approved. If you think this is a mistake, please contact support.",
    suspended: "Your profile is hidden from clients for now. Please contact support.",
  };
  return (
    <Card className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold text-navy-900">Verification</h2>
        <StatusPill tone={STATUS_TONE[status]}>{STATUS_LABELS[status]}</StatusPill>
      </div>
      <p className="text-navy-800">{message[status]}</p>
      {latest?.reason &&
        (status === "reupload_requested" || status === "rejected" || status === "suspended") && (
          <Notice tone="warn" title="Note from our team">
            {latest.reason}
          </Notice>
        )}
      {profile.submitted_at && (
        <p className="text-sm text-navy-600">Submitted on {formatDate(profile.submitted_at)}</p>
      )}
    </Card>
  );
}

function ProfileForm({
  profile,
  onSaved,
}: {
  profile: DoctorProfile;
  onSaved: (p: DoctorProfile) => void;
}) {
  const { languages, specialties } = useCatalog();
  const { busy, error, fields, run } = useSubmit();
  const [saved, setSaved] = useState(false);
  const status = profile.verification_status;
  const fullyEditable = status === "draft" || status === "reupload_requested";
  const practiceEditable = fullyEditable || status === "approved";

  const [form, setForm] = useState({
    practitioner_type: profile.practitioner_type,
    gender: profile.gender,
    qualification: profile.qualification,
    bio: profile.bio,
    registration_number: profile.registration_number,
    registration_body: profile.registration_body,
    registration_state: profile.registration_state,
    languages: profile.languages,
    specialties: profile.specialties,
    fee_video: paiseToInput(profile.fee_video_paise),
    fee_chat: paiseToInput(profile.fee_chat_paise),
  });
  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => {
    setSaved(false);
    setForm((f) => ({ ...f, [key]: value }));
  };

  const bodies = ALLOWED_BODIES[form.practitioner_type];
  const needsRegistration = REGISTRATION_REQUIRED.includes(form.practitioner_type);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const feeVideo = toPaise(form.fee_video);
    const feeChat = toPaise(form.fee_chat);
    const body: Record<string, unknown> = {
      gender: form.gender,
      bio: form.bio,
      languages: form.languages,
      specialties: form.specialties,
      fee_video_paise: feeVideo,
      fee_chat_paise: feeChat,
    };
    if (fullyEditable) {
      Object.assign(body, {
        practitioner_type: form.practitioner_type,
        qualification: form.qualification,
        registration_number: form.registration_number,
        registration_body: form.registration_body,
        registration_state:
          form.registration_body === "state_council" ? form.registration_state : "",
      });
    }
    const updated = await run(async () => {
      if (Number.isNaN(feeVideo) || Number.isNaN(feeChat)) {
        throw new ApiError(400, "Please check the highlighted fields.", {
          ...(Number.isNaN(feeVideo) ? { fee_video_paise: ["Enter an amount in rupees."] } : {}),
          ...(Number.isNaN(feeChat) ? { fee_chat_paise: ["Enter an amount in rupees."] } : {}),
        });
      }
      return api<DoctorProfile>("/doctor/profile/", { method: "PATCH", body });
    });
    if (updated) {
      onSaved(updated);
      setSaved(true);
    }
  }

  return (
    <Card>
      <form onSubmit={onSubmit} className="space-y-6" noValidate>
        <h2 className="text-lg font-semibold text-navy-900">Details</h2>
        {!practiceEditable && (
          <Notice>
            Your profile can&apos;t be edited while it&apos;s {STATUS_LABELS[status].toLowerCase()}.
          </Notice>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        {saved && <Notice tone="success">Saved.</Notice>}

        <fieldset disabled={!practiceEditable} className="space-y-6">
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Profession" errors={fields.practitioner_type}>
              {(p) => (
                <select
                  {...p}
                  disabled={!fullyEditable}
                  value={form.practitioner_type}
                  onChange={(e) => {
                    const type = e.target.value as PractitionerType;
                    set("practitioner_type", type);
                    if (
                      !ALLOWED_BODIES[type].includes(form.registration_body as RegistrationBody)
                    ) {
                      set("registration_body", "");
                    }
                  }}
                >
                  {Object.entries(PRACTITIONER_LABELS).map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field label="Gender" hint="Clients can filter by this." errors={fields.gender}>
              {(p) => (
                <select
                  {...p}
                  value={form.gender}
                  onChange={(e) => set("gender", e.target.value as Gender | "")}
                >
                  <option value="">Prefer not to say</option>
                  {(["female", "male", "non_binary"] as const).map((g) => (
                    <option key={g} value={g}>
                      {GENDER_LABELS[g]}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>

          <Field
            label="Highest qualification"
            hint="For example: M.Phil Clinical Psychology"
            errors={fields.qualification}
          >
            {(p) => (
              <input
                {...p}
                disabled={!fullyEditable}
                value={form.qualification}
                onChange={(e) => set("qualification", e.target.value)}
              />
            )}
          </Field>

          <div className="grid gap-5 sm:grid-cols-2">
            <Field
              label={needsRegistration ? "Registration body" : "Registration body (optional)"}
              errors={fields.registration_body}
            >
              {(p) => (
                <select
                  {...p}
                  disabled={!fullyEditable}
                  value={form.registration_body}
                  onChange={(e) =>
                    set("registration_body", e.target.value as RegistrationBody | "")
                  }
                >
                  <option value="">Choose…</option>
                  {bodies.map((b) => (
                    <option key={b} value={b}>
                      {BODY_LABELS[b]}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field
              label={needsRegistration ? "Registration number" : "Registration number (optional)"}
              errors={fields.registration_number}
            >
              {(p) => (
                <input
                  {...p}
                  disabled={!fullyEditable}
                  value={form.registration_number}
                  onChange={(e) => set("registration_number", e.target.value)}
                />
              )}
            </Field>
          </div>

          {form.registration_body === "state_council" && (
            <Field label="Which state council?" errors={fields.registration_state}>
              {(p) => (
                <input
                  {...p}
                  disabled={!fullyEditable}
                  value={form.registration_state}
                  onChange={(e) => set("registration_state", e.target.value)}
                />
              )}
            </Field>
          )}

          <ChoiceList
            legend="Languages you can hold sessions in"
            hint="Clients only see doctors who share one of their languages."
            options={languages.map((l) => ({ value: l.code, label: l.name }))}
            value={form.languages}
            onChange={(v) => set("languages", v)}
            errors={fields.languages}
          />

          <ChoiceList
            legend="Specialties"
            options={specialties.map((s) => ({ value: s.slug, label: s.name }))}
            value={form.specialties}
            onChange={(v) => set("specialties", v)}
            errors={fields.specialties}
          />

          <div className="grid gap-5 sm:grid-cols-2">
            <Field
              label="Video session fee (₹, 50 minutes)"
              hint="Leave blank if you don't offer video."
              errors={fields.fee_video_paise}
            >
              {(p) => (
                <input
                  {...p}
                  inputMode="decimal"
                  value={form.fee_video}
                  onChange={(e) => set("fee_video", e.target.value)}
                />
              )}
            </Field>
            <Field
              label="Chat session fee (₹, 50 minutes)"
              hint="Leave blank if you don't offer chat."
              errors={fields.fee_chat_paise}
            >
              {(p) => (
                <input
                  {...p}
                  inputMode="decimal"
                  value={form.fee_chat}
                  onChange={(e) => set("fee_chat", e.target.value)}
                />
              )}
            </Field>
          </div>

          <Field
            label="About you"
            hint="A few lines about how you work. Clients read this before booking."
            errors={fields.bio}
          >
            {(p) => (
              <textarea
                {...p}
                rows={5}
                value={form.bio}
                onChange={(e) => set("bio", e.target.value)}
              />
            )}
          </Field>

          {practiceEditable && (
            <Button type="submit" busy={busy}>
              Save details
            </Button>
          )}
        </fieldset>
      </form>
    </Card>
  );
}

function SubmitCard({ onSubmitted }: { onSubmitted: (p: DoctorProfile) => void }) {
  const { busy, error, fields, run } = useSubmit();
  const missing = fields.missing ?? [];

  async function submit() {
    const updated = await run(() =>
      api<DoctorProfile>("/doctor/profile/submit/", { method: "POST" }),
    );
    if (updated) onSubmitted(updated);
  }

  return (
    <Card className="space-y-4">
      <h2 className="text-lg font-semibold text-navy-900">Submit for review</h2>
      <p className="text-navy-800">
        Save your details first. Once you submit, our team checks your registration against the
        official register and reviews your documents.
      </p>
      {error && (
        <Notice tone="error" title={missing.length ? "Still needed" : undefined}>
          {missing.length ? (
            <ul className="list-disc pl-5">
              {missing.map((m) => (
                <li key={m}>{MISSING_LABELS[m] ?? m}</li>
              ))}
            </ul>
          ) : (
            error
          )}
        </Notice>
      )}
      <Button onClick={submit} busy={busy}>
        Submit for review
      </Button>
    </Card>
  );
}
