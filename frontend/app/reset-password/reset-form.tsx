"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { Button, Card, Field, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

export function ResetForm() {
  const params = useSearchParams();
  const uid = params.get("uid") ?? "";
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const { busy, error, fields, run, setError } = useSubmit();

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== confirm) {
      setError("The two passwords don't match.");
      return;
    }
    const ok = await run(() =>
      api("/auth/password/reset/", {
        method: "POST",
        body: { uid, token, new_password: password },
      }),
    );
    if (ok !== undefined) {
      setPassword("");
      setConfirm("");
      setDone(true);
    }
  }

  if (!uid || !token) {
    return (
      <Notice tone="error">
        This link is incomplete. Please open it straight from the email, or{" "}
        <Link href="/forgot-password" className="font-semibold underline">
          ask for a new one
        </Link>
        .
      </Notice>
    );
  }

  return (
    <div className="space-y-6">
      <PageTitle
        title="Choose a new password"
        intro="Use at least 10 characters. A short phrase is easy to remember and hard to guess."
      />
      <Card>
        {done ? (
          <div className="space-y-4">
            <Notice tone="success">Your password is changed. You can log in now.</Notice>
            <Link
              href="/login"
              className="block rounded-xl bg-teal-700 px-4 py-3 text-center font-semibold text-white hover:bg-teal-800"
            >
              Log in
            </Link>
          </div>
        ) : (
          <form onSubmit={onSubmit} className="space-y-5" noValidate>
            {error && (
              <Notice tone="error">
                {error}{" "}
                {error.includes("expired") && (
                  <Link href="/forgot-password" className="font-semibold underline">
                    Ask for a new link
                  </Link>
                )}
              </Notice>
            )}
            <Field label="New password" errors={fields.new_password}>
              {(p) => (
                <input
                  {...p}
                  type="password"
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              )}
            </Field>
            <Field label="Type it again">
              {(p) => (
                <input
                  {...p}
                  type="password"
                  autoComplete="new-password"
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                />
              )}
            </Field>
            <Button type="submit" busy={busy} disabled={!password || !confirm} className="w-full">
              Save new password
            </Button>
          </form>
        )}
      </Card>
    </div>
  );
}
