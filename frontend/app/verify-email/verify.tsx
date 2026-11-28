"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback } from "react";

import { Loading, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useLoad } from "@/lib/use-load";

export function VerifyEmail() {
  const token = useSearchParams().get("token") ?? "";
  const { me } = useSession();
  const fetcher = useCallback(
    () =>
      token
        ? api<{ detail: string }>("/auth/email/verify/", { method: "POST", body: { token } })
        : Promise.reject(new Error("missing")),
    [token],
  );
  const { data, error } = useLoad(
    fetcher,
    "This link has expired or isn't valid. Send a new one from Account.",
  );

  return (
    <div className="space-y-6">
      <PageTitle title="Confirm your email" />
      {!data && !error && <Loading label="Confirming" />}
      {data && <Notice tone="success">{data.detail}</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
      {(data || error) && (
        <Link
          href={me ? "/account" : "/login"}
          className="inline-block font-semibold text-teal-800 underline"
        >
          {me ? "Go to your account" : "Log in"}
        </Link>
      )}
    </div>
  );
}
