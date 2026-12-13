"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Button, Card, Checkbox, Field, Notice } from "@/components/ui";
import { api } from "@/lib/api";
import { PRACTITIONER_LABELS, SEX_LABELS } from "@/lib/labels";
import { afterLogin, safeNext } from "@/lib/routing";
import { useSession } from "@/lib/session";
import type { Me, PractitionerType, Sex } from "@/lib/types";
import { useSubmit } from "@/lib/use-submit";

type Kind = "client" | "doctor";

export function RegisterForm({ kind }: { kind: Kind }) {
  const router = useRouter();
  // Where to go afterwards, e.g. back to the time picked on a doctor's profile.
  const wanted = safeNext(useSearchParams().get("next"));
  const { refresh } = useSession();
  const { busy, error, fields, run } = useSubmit();
  const [form, setForm] = useState({
    full_name: "",
    display_name: "",
    email: "",
    phone: "",
    password: "",
    date_of_birth: "",
    sex: "" as Sex | "",
    practitioner_type: "psychologist" as PractitionerType,
    accept_terms: false,
    accept_privacy: false,
  });
  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const common = {
      full_name: form.full_name,
      email: form.email,
      phone: form.phone,
      password: form.password,
      accept_terms: form.accept_terms,
      accept_privacy: form.accept_privacy,
    };
    const body =
      kind === "client"
        ? {
            ...common,
            display_name: form.display_name,
            date_of_birth: form.date_of_birth || null,
            sex: form.sex,
          }
        : { ...common, practitioner_type: form.practitioner_type };
    const me = await run(() => api<Me>(`/auth/register/${kind}/`, { method: "POST", body }));
    if (!me) return;
    await refresh();
    const home = afterLogin(me);
    if (home.startsWith("/mfa/")) {
      router.replace(wanted ? `${home}?next=${encodeURIComponent(wanted)}` : home);
    } else {
      router.replace(wanted ?? home);
    }
  }

  return (
    <Card>
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        {error && <Notice tone="error">{error}</Notice>}

        {kind === "doctor" && (
          <Field label="I am a" errors={fields.practitioner_type}>
            {(p) => (
              <select
                {...p}
                value={form.practitioner_type}
                onChange={(e) => set("practitioner_type", e.target.value as PractitionerType)}
              >
                {Object.entries(PRACTITIONER_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}

        <Field
          label="Full name"
          hint={kind === "doctor" ? "As it appears on your registration." : undefined}
          errors={fields.full_name}
        >
          {(p) => (
            <input
              {...p}
              autoComplete="name"
              value={form.full_name}
              onChange={(e) => set("full_name", e.target.value)}
            />
          )}
        </Field>

        {kind === "client" && (
          <Field
            label="What should your doctor call you? (optional)"
            hint="A first name or nickname is fine. If you leave this blank, your doctor sees your full name."
            errors={fields.display_name}
          >
            {(p) => (
              <input
                {...p}
                autoComplete="nickname"
                value={form.display_name}
                onChange={(e) => set("display_name", e.target.value)}
              />
            )}
          </Field>
        )}

        <Field
          label="Email"
          hint="Only used to contact you. Never shown to anyone else."
          errors={fields.email}
        >
          {(p) => (
            <input
              {...p}
              type="email"
              autoComplete="email"
              value={form.email}
              onChange={(e) => set("email", e.target.value)}
            />
          )}
        </Field>

        <Field
          label="Mobile number"
          hint="An Indian mobile number. Never shown to anyone else."
          errors={fields.phone}
        >
          {(p) => (
            <input
              {...p}
              type="tel"
              autoComplete="tel"
              inputMode="tel"
              value={form.phone}
              onChange={(e) => set("phone", e.target.value)}
            />
          )}
        </Field>

        {kind === "client" && (
          <Field
            label="Date of birth"
            hint="MindCare is for adults (18+) for now. Your age appears on any prescription a psychiatrist writes for you."
            errors={fields.date_of_birth}
          >
            {(p) => (
              <input
                {...p}
                type="date"
                autoComplete="bday"
                value={form.date_of_birth}
                onChange={(e) => set("date_of_birth", e.target.value)}
              />
            )}
          </Field>
        )}

        {kind === "client" && (
          <Field
            label="Sex"
            hint="Needed on prescriptions. Only you and your doctor see it."
            errors={fields.sex}
          >
            {(p) => (
              <select
                {...p}
                value={form.sex}
                onChange={(e) => set("sex", e.target.value as Sex | "")}
              >
                <option value="">Choose…</option>
                {(Object.keys(SEX_LABELS) as Sex[]).map((s) => (
                  <option key={s} value={s}>
                    {SEX_LABELS[s]}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}

        <Field
          label="Password"
          hint="At least 10 characters. A short phrase is easier to remember."
          errors={fields.password}
        >
          {(p) => (
            <input
              {...p}
              type="password"
              autoComplete="new-password"
              value={form.password}
              onChange={(e) => set("password", e.target.value)}
            />
          )}
        </Field>

        <div className="space-y-3">
          <Checkbox
            label="I agree to MindCare's terms of use."
            checked={form.accept_terms}
            onChange={(v) => set("accept_terms", v)}
            errors={fields.accept_terms}
          />
          <Checkbox
            label="I agree to MindCare's privacy policy, including how my health information is stored."
            checked={form.accept_privacy}
            onChange={(v) => set("accept_privacy", v)}
            errors={fields.accept_privacy}
          />
          <p className="text-sm text-navy-600">
            Read the{" "}
            <Link href="/terms" target="_blank" className="font-semibold text-teal-800 underline">
              terms of use
            </Link>{" "}
            and{" "}
            <Link
              href="/privacy-policy"
              target="_blank"
              className="font-semibold text-teal-800 underline"
            >
              privacy policy
            </Link>{" "}
            (open in a new tab).
          </p>
        </div>

        <Button type="submit" busy={busy} className="w-full">
          Create account
        </Button>
        <p className="text-center text-sm text-navy-600">
          Already have an account?{" "}
          <Link
            href={wanted ? `/login?next=${encodeURIComponent(wanted)}` : "/login"}
            className="font-semibold text-teal-800 underline"
          >
            Log in
          </Link>
        </p>
      </form>
    </Card>
  );
}
