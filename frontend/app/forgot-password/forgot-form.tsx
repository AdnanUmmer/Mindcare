"use client";

import Link from "next/link";
import { useState } from "react";

import { Button, Card, Field, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

export function ForgotForm() {
  const [identifier, setIdentifier] = useState("");
  const [sent, setSent] = useState<string | null>(null);
  const { busy, error, fields, run } = useSubmit();

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const res = await run(() =>
      api<{ detail: string }>("/auth/password/forgot/", { method: "POST", body: { identifier } }),
    );
    if (res) setSent(res.detail);
  }

  return (
    <div className="space-y-6">
      <PageTitle
        title="Forgot your password?"
        intro="It happens. Enter the email or mobile number on your account and we'll email you a link to choose a new one."
      />
      <Card>
        {sent ? (
          <div className="space-y-4">
            <Notice tone="success">{sent}</Notice>
            <p className="text-sm text-navy-600">
              The link works once, for an hour. No email? Check spam, or try again in a few minutes.
            </p>
            <Link href="/login" className="font-semibold text-teal-800 underline">
              Back to log in
            </Link>
          </div>
        ) : (
          <form onSubmit={onSubmit} className="space-y-5" noValidate>
            {error && <Notice tone="error">{error}</Notice>}
            <Field label="Email or mobile number" errors={fields.identifier}>
              {(p) => (
                <input
                  {...p}
                  autoComplete="username"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                />
              )}
            </Field>
            <Button type="submit" busy={busy} disabled={!identifier.trim()} className="w-full">
              Email me a reset link
            </Button>
            <p className="text-center text-sm text-navy-600">
              Remembered it?{" "}
              <Link href="/login" className="font-semibold text-teal-800 underline">
                Log in
              </Link>
            </p>
          </form>
        )}
      </Card>
    </div>
  );
}
