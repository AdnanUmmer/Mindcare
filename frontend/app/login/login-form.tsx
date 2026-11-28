"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Button, Card, Field, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { afterLogin, safeNext } from "@/lib/routing";
import { useSession } from "@/lib/session";
import type { MfaState } from "@/lib/types";
import { useSubmit } from "@/lib/use-submit";

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const { refresh } = useSession();
  const { busy, error, fields, run } = useSubmit();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const state = await run(() =>
      api<MfaState>("/auth/login/", { method: "POST", body: { identifier, password } }),
    );
    if (!state) return;
    setPassword("");
    const me = await refresh();
    const next = afterLogin({ ...state, role: me?.role });
    const wanted = safeNext(params.get("next"));
    if (next.startsWith("/mfa/")) {
      router.replace(wanted ? `${next}?next=${encodeURIComponent(wanted)}` : next);
    } else {
      router.replace(wanted ?? next);
    }
  }

  return (
    <div className="space-y-6">
      <PageTitle title="Log in" intro="Welcome back. Take your time." />
      <Card>
        <form onSubmit={onSubmit} className="space-y-5" noValidate>
          {error && <Notice tone="error">{error}</Notice>}
          <Field label="Email or mobile number" errors={fields.identifier}>
            {(p) => (
              <input
                {...p}
                autoComplete="username"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                required
              />
            )}
          </Field>
          <Field label="Password" errors={fields.password}>
            {(p) => (
              <input
                {...p}
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            )}
          </Field>
          <p className="-mt-2 text-right text-sm">
            <Link href="/forgot-password" className="font-semibold text-teal-800 underline">
              Forgot password?
            </Link>
          </p>
          <Button type="submit" busy={busy} className="w-full">
            Log in
          </Button>
        </form>
      </Card>
      <p className="text-center text-sm text-navy-600">
        New here?{" "}
        <Link
          href={
            safeNext(params.get("next"))
              ? `/register/client?next=${encodeURIComponent(safeNext(params.get("next"))!)}`
              : "/register"
          }
          className="font-semibold text-teal-800 underline"
        >
          Create an account
        </Link>
      </p>
    </div>
  );
}
