"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, Card, Field, Loading, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { HOME_FOR_ROLE, safeNext } from "@/lib/routing";
import { useSession } from "@/lib/session";
import { useSubmit } from "@/lib/use-submit";

export function MfaVerify() {
  const router = useRouter();
  const params = useSearchParams();
  const { me, loading, refresh } = useSession();
  const { busy, error, fields, run } = useSubmit();
  const [token, setToken] = useState("");
  const [backup, setBackup] = useState(false);

  useEffect(() => {
    if (!loading && !me) router.replace("/login");
  }, [loading, me, router]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const ok = await run(() =>
      api("/auth/mfa/verify/", { method: "POST", body: { token: token.replace(/\s/g, "") } }),
    );
    if (ok === undefined) return;
    const fresh = await refresh();
    if (fresh) router.replace(safeNext(params.get("next")) ?? HOME_FOR_ROLE[fresh.role]);
  }

  if (loading || !me) return <Loading />;

  return (
    <div className="space-y-6">
      <PageTitle
        title="Enter your code"
        intro={
          backup
            ? "Enter one of the backup codes you saved. Each code works once."
            : "Open your authenticator app and enter the 6-digit code for MindCare."
        }
      />
      <Card>
        <form onSubmit={onSubmit} className="space-y-5" noValidate>
          {error && <Notice tone="error">{error}</Notice>}
          <Field label={backup ? "Backup code" : "6-digit code"} errors={fields.token}>
            {(p) => (
              <input
                {...p}
                inputMode={backup ? "text" : "numeric"}
                autoComplete="one-time-code"
                value={token}
                onChange={(e) => setToken(e.target.value)}
              />
            )}
          </Field>
          <Button type="submit" busy={busy} className="w-full">
            Continue
          </Button>
          <Button variant="quiet" onClick={() => setBackup((b) => !b)} className="w-full">
            {backup ? "Use my authenticator app" : "Use a backup code instead"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
