"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { gateFor } from "@/lib/routing";
import { useSession } from "@/lib/session";
import type { Me, Role } from "@/lib/types";

import { Loading } from "./ui";

/**
 * Shows children only to a signed-in, MFA-complete user with one of `roles`.
 * This is a UX guard. The API enforces the same rules on every request.
 */
export function RequireRole({
  roles,
  children,
}: {
  roles: Role[];
  children: (me: Me) => React.ReactNode;
}) {
  const { me, loading } = useSession();
  const router = useRouter();
  const pathname = usePathname();
  const target = loading ? null : gateFor(me, roles);

  useEffect(() => {
    if (!target) return;
    const next = target === "/login" ? `/login?next=${encodeURIComponent(pathname)}` : target;
    router.replace(next);
  }, [target, pathname, router]);

  if (loading || target || !me) return <Loading />;
  return <>{children(me)}</>;
}
