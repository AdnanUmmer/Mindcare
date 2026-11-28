"use client";

import { createContext, use, useCallback, useEffect, useMemo, useState } from "react";

import { api, ApiError } from "./api";
import type { Me } from "./types";

interface SessionValue {
  me: Me | null;
  loading: boolean;
  /** Re-read the signed-in user (after login, MFA, logout). */
  refresh: () => Promise<Me | null>;
  logout: () => Promise<void>;
}

const SessionContext = createContext<SessionValue | null>(null);

export async function fetchMe(): Promise<Me | null> {
  try {
    return await api<Me>("/auth/me/");
  } catch (err) {
    if (err instanceof ApiError && (err.status === 401 || err.status === 403)) return null;
    throw err;
  }
}

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const value = await fetchMe();
      setMe(value);
      return value;
    } catch {
      setMe(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await api("/auth/logout/", { method: "POST" });
    } finally {
      setMe(null);
    }
  }, []);

  useEffect(() => {
    let live = true;
    fetchMe()
      .catch(() => null)
      .then((value) => {
        if (!live) return;
        setMe(value);
        setLoading(false);
      });
    return () => {
      live = false;
    };
  }, []);

  const value = useMemo(() => ({ me, loading, refresh, logout }), [me, loading, refresh, logout]);
  return <SessionContext value={value}>{children}</SessionContext>;
}

export function useSession(): SessionValue {
  const value = use(SessionContext);
  if (!value) throw new Error("useSession must be used inside <SessionProvider>");
  return value;
}
