"use client";

import { useRouter, useSearchParams } from "next/navigation";
import QRCode from "qrcode";
import { useEffect, useState } from "react";

import { Button, Card, Field, Loading, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { HOME_FOR_ROLE, safeNext } from "@/lib/routing";
import { useSession } from "@/lib/session";
import { useSubmit } from "@/lib/use-submit";

interface Setup {
  otpauth_url: string;
  secret: string;
}

export function MfaSetup() {
  const router = useRouter();
  const params = useSearchParams();
  const { me, loading, refresh } = useSession();
  const [setup, setSetup] = useState<Setup | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [token, setToken] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const start = useSubmit();
  const confirm = useSubmit();

  useEffect(() => {
    if (!loading && !me) router.replace("/login");
  }, [loading, me, router]);

  async function begin() {
    const data = await start.run(() => api<Setup>("/auth/mfa/totp/setup/", { method: "POST" }));
    if (!data) return;
    setSetup(data);
    // Drawn in the browser. The secret is never sent to a third-party QR service.
    setQr(await QRCode.toDataURL(data.otpauth_url, { margin: 1, width: 220 }));
  }

  async function onConfirm(e: React.FormEvent) {
    e.preventDefault();
    const res = await confirm.run(() =>
      api<{ backup_codes: string[] }>("/auth/mfa/totp/confirm/", {
        method: "POST",
        body: { token: token.replace(/\s/g, "") },
      }),
    );
    if (!res) return;
    setCodes(res.backup_codes);
    setSetup(null);
    await refresh();
  }

  if (loading || !me) return <Loading />;

  if (codes) {
    return (
      <div className="space-y-6">
        <PageTitle title="Save your backup codes" />
        <Card className="space-y-4">
          <p className="text-navy-800">
            If you lose your phone, each of these codes lets you sign in once. Keep them somewhere
            safe and private. You won&apos;t see them again.
          </p>
          <ul className="grid grid-cols-2 gap-2 rounded-xl bg-offwhite p-4 font-mono text-base">
            {codes.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
          <Button
            onClick={() => router.replace(safeNext(params.get("next")) ?? HOME_FOR_ROLE[me.role])}
          >
            I&apos;ve saved them, continue
          </Button>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageTitle
        title="Set up two-step sign-in"
        intro={
          me.mfa_required
            ? "Doctors and admins need this to protect client information."
            : "Optional, but it keeps your account safer."
        }
      />
      <Card className="space-y-5">
        {!setup ? (
          <>
            <p className="text-navy-800">
              You&apos;ll need an authenticator app on your phone, such as Google Authenticator or
              Microsoft Authenticator.
            </p>
            {start.error && <Notice tone="error">{start.error}</Notice>}
            <Button onClick={begin} busy={start.busy}>
              Start
            </Button>
          </>
        ) : (
          <form onSubmit={onConfirm} className="space-y-5" noValidate>
            <ol className="list-decimal space-y-2 pl-5 text-navy-800">
              <li>Open your authenticator app and scan this code.</li>
              <li>Enter the 6-digit code the app shows.</li>
            </ol>
            {qr && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={qr}
                width={220}
                height={220}
                alt="QR code to add MindCare to your authenticator app"
                className="rounded-xl border border-line"
              />
            )}
            <details className="text-sm text-navy-600">
              <summary className="cursor-pointer">Can&apos;t scan? Enter this key instead</summary>
              <code className="mt-2 block break-all rounded-lg bg-offwhite p-3 text-navy-800">
                {setup.secret}
              </code>
            </details>
            {confirm.error && <Notice tone="error">{confirm.error}</Notice>}
            <Field label="6-digit code" errors={confirm.fields.token}>
              {(p) => (
                <input
                  {...p}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                />
              )}
            </Field>
            <Button type="submit" busy={confirm.busy}>
              Confirm
            </Button>
          </form>
        )}
      </Card>
    </div>
  );
}
