"use client";

import Link from "next/link";
import { useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Card, Field, Notice, PageTitle, StatusPill } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { SEX_LABELS } from "@/lib/labels";
import type { Me, Sex } from "@/lib/types";
import { useSubmit } from "@/lib/use-submit";

export function Account() {
  return (
    <RequireRole roles={["client", "doctor", "admin"]}>{(me) => <Inner me={me} />}</RequireRole>
  );
}

function Inner({ me }: { me: Me }) {
  return (
    <div className="space-y-6">
      <PageTitle title="Account" intro="Your sign-in details, password and security." />
      {me.role === "client" ? <NameCard me={me} /> : <ReadOnlyName me={me} />}
      {me.role === "client" && <AboutYouCard me={me} />}
      <EmailCard me={me} />
      <PasswordCard />
      <SecurityCard me={me} />
    </div>
  );
}

function NameCard({ me }: { me: Me }) {
  const { refresh } = useSession();
  const [form, setForm] = useState({ full_name: me.full_name, display_name: me.display_name });
  const [saved, setSaved] = useState(false);
  const { busy, error, fields, run } = useSubmit();

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaved(false);
    const updated = await run(() => api<Me>("/auth/account/", { method: "PATCH", body: form }));
    if (updated) {
      // Show what was saved: a blank display name becomes the full name.
      setForm({ full_name: updated.full_name, display_name: updated.display_name });
      setSaved(true);
      await refresh();
    }
  }

  return (
    <Card>
      <form onSubmit={save} className="space-y-4" noValidate>
        <h2 className="text-lg font-semibold text-navy-900">Your name</h2>
        {error && <Notice tone="error">{error}</Notice>}
        {saved && <Notice tone="success">Saved.</Notice>}
        <Field label="Full name" errors={fields.full_name}>
          {(p) => (
            <input
              {...p}
              autoComplete="name"
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            />
          )}
        </Field>
        <Field
          label="Name your doctor sees"
          hint="A first name or nickname is fine. Leave it blank to show your full name."
          errors={fields.display_name}
        >
          {(p) => (
            <input
              {...p}
              autoComplete="nickname"
              value={form.display_name}
              onChange={(e) => setForm({ ...form, display_name: e.target.value })}
            />
          )}
        </Field>
        <Button type="submit" busy={busy}>
          Save
        </Button>
      </form>
    </Card>
  );
}

function AboutYouCard({ me }: { me: Me }) {
  const { refresh } = useSession();
  const [form, setForm] = useState({ date_of_birth: me.date_of_birth ?? "", sex: me.sex });
  const [saved, setSaved] = useState(false);
  const { busy, error, fields, run } = useSubmit();
  const missing = !me.date_of_birth || !me.sex;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaved(false);
    const body = { date_of_birth: form.date_of_birth || null, sex: form.sex };
    const updated = await run(() => api<Me>("/auth/account/", { method: "PATCH", body }));
    if (updated) {
      setSaved(true);
      await refresh();
    }
  }

  return (
    <Card>
      <form onSubmit={save} className="space-y-4" noValidate>
        <div>
          <h2 className="text-lg font-semibold text-navy-900">Age and sex</h2>
          <p className="text-sm text-navy-600">
            A prescription must show your age and sex, so we need these before you book. Only you
            and your doctors see them.
          </p>
        </div>
        {missing && !saved && (
          <Notice tone="warn">Please add these so you can book a session.</Notice>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        {saved && <Notice tone="success">Saved.</Notice>}
        <Field label="Date of birth" errors={fields.date_of_birth}>
          {(p) => (
            <input
              {...p}
              type="date"
              autoComplete="bday"
              value={form.date_of_birth}
              onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })}
            />
          )}
        </Field>
        <Field label="Sex" errors={fields.sex}>
          {(p) => (
            <select
              {...p}
              value={form.sex}
              onChange={(e) => setForm({ ...form, sex: e.target.value as Sex | "" })}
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
        <Button type="submit" busy={busy}>
          Save age and sex
        </Button>
      </form>
    </Card>
  );
}

function ReadOnlyName({ me }: { me: Me }) {
  return (
    <Card className="space-y-2">
      <h2 className="text-lg font-semibold text-navy-900">Your name</h2>
      <p className="text-navy-900">{me.full_name}</p>
      <p className="text-sm text-navy-600">
        {me.role === "doctor"
          ? "Your name is part of your verified profile. To change it, contact us so we can re-check your registration."
          : "To change an administrator's name, contact the account owner."}
      </p>
    </Card>
  );
}

function EmailCard({ me }: { me: Me }) {
  const { busy, error, run } = useSubmit();
  const [sent, setSent] = useState(false);

  async function resend() {
    const ok = await run(() => api("/auth/email/verify/send/", { method: "POST" }));
    if (ok !== undefined) setSent(true);
  }

  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold text-navy-900">Contact details</h2>
      <p className="text-sm text-navy-600">
        Used only for sign-in, receipts and session reminders. Never shown to{" "}
        {me.role === "doctor" ? "clients" : "doctors"}.
      </p>
      <dl className="divide-y divide-line rounded-2xl bg-offwhite px-4 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 py-3">
          <dt className="text-navy-600">Email</dt>
          <dd className="flex items-center gap-2 font-semibold text-navy-900">
            {me.email}
            <StatusPill tone={me.email_verified ? "success" : "warn"}>
              {me.email_verified ? "Confirmed" : "Not confirmed"}
            </StatusPill>
          </dd>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 py-3">
          <dt className="text-navy-600">Mobile</dt>
          <dd className="font-semibold text-navy-900">{me.phone}</dd>
        </div>
      </dl>
      {!me.email_verified && (
        <div className="space-y-2">
          {error && <Notice tone="error">{error}</Notice>}
          {sent ? (
            <Notice tone="success">
              We&apos;ve sent a link to your email. It works for 3 days.
            </Notice>
          ) : (
            <Button variant="secondary" busy={busy} onClick={resend}>
              Send me a confirmation link
            </Button>
          )}
        </div>
      )}
      <p className="text-sm text-navy-600">
        To change your email or mobile number,{" "}
        <Link href="/contact" className="font-semibold text-teal-800 underline">
          contact us
        </Link>
        . We check it&apos;s really you first.
      </p>
    </Card>
  );
}

function PasswordCard() {
  const [form, setForm] = useState({ current_password: "", new_password: "", confirm: "" });
  const [done, setDone] = useState(false);
  const { busy, error, fields, run, setError } = useSubmit();

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setDone(false);
    if (form.new_password !== form.confirm) {
      setError("The two new passwords don't match.");
      return;
    }
    const ok = await run(() =>
      api("/auth/password/change/", {
        method: "POST",
        body: { current_password: form.current_password, new_password: form.new_password },
      }),
    );
    if (ok !== undefined) {
      setForm({ current_password: "", new_password: "", confirm: "" });
      setDone(true);
    }
  }

  return (
    <Card>
      <form onSubmit={save} className="space-y-4" noValidate>
        <h2 className="text-lg font-semibold text-navy-900">Change password</h2>
        {error && <Notice tone="error">{error}</Notice>}
        {done && (
          <Notice tone="success">
            Your password is changed. Any other devices signed in to your account have been signed
            out.
          </Notice>
        )}
        <Field label="Current password" errors={fields.current_password}>
          {(p) => (
            <input
              {...p}
              type="password"
              autoComplete="current-password"
              value={form.current_password}
              onChange={(e) => setForm({ ...form, current_password: e.target.value })}
            />
          )}
        </Field>
        <Field label="New password" hint="At least 10 characters." errors={fields.new_password}>
          {(p) => (
            <input
              {...p}
              type="password"
              autoComplete="new-password"
              value={form.new_password}
              onChange={(e) => setForm({ ...form, new_password: e.target.value })}
            />
          )}
        </Field>
        <Field label="Type the new password again">
          {(p) => (
            <input
              {...p}
              type="password"
              autoComplete="new-password"
              value={form.confirm}
              onChange={(e) => setForm({ ...form, confirm: e.target.value })}
            />
          )}
        </Field>
        <Button
          type="submit"
          busy={busy}
          disabled={!form.current_password || !form.new_password || !form.confirm}
        >
          Change password
        </Button>
      </form>
    </Card>
  );
}

function SecurityCard({ me }: { me: Me }) {
  return (
    <Card className="space-y-3">
      <h2 className="text-lg font-semibold text-navy-900">Two-step sign-in</h2>
      {me.mfa_enrolled ? (
        <p className="text-navy-800">
          <StatusPill tone="success">On</StatusPill> You enter a code from your authenticator app
          when you log in.
        </p>
      ) : (
        <p className="text-navy-800">
          Off. Adding a code from your phone when you log in keeps your account safe even if someone
          learns your password.
        </p>
      )}
      <div className="flex flex-wrap gap-4 text-sm">
        <Link href="/mfa/setup" className="font-semibold text-teal-800 underline">
          {me.mfa_enrolled ? "Move to a new phone" : "Turn on two-step sign-in"}
        </Link>
        <Link href="/privacy" className="font-semibold text-teal-800 underline">
          Your data: copy, correct or delete
        </Link>
      </div>
    </Card>
  );
}
