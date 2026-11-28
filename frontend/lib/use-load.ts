"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError } from "./api";

export function loadErrorMessage(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

interface Snapshot<T> {
  source: () => Promise<T>;
  data: T | null;
  error: string | null;
}

export interface Loaded<T> {
  /** `null` while loading, or after a first load that failed. */
  data: T | null;
  error: string | null;
  /** Fetch again, keeping what's shown until the new answer arrives. */
  reload: () => Promise<void>;
  /** Replace the data with a value the page already has (for example, a save response). */
  setData: (data: T) => void;
}

/**
 * Loads data on mount and again whenever `fetcher` changes. Memoise `fetcher` with `useCallback`,
 * listing what the request depends on (a filter, an id).
 *
 * Each result is tied to the fetcher that produced it, so a changed filter shows the loading
 * state straight away, and a slow answer to an earlier request is ignored rather than shown.
 */
export function useLoad<T>(
  fetcher: () => Promise<T>,
  fallback = "Something went wrong loading this page.",
): Loaded<T> {
  const [snapshot, setSnapshot] = useState<Snapshot<T> | null>(null);

  useEffect(() => {
    let live = true;
    fetcher().then(
      (data) => {
        if (live) setSnapshot({ source: fetcher, data, error: null });
      },
      (err: unknown) => {
        if (live)
          setSnapshot({ source: fetcher, data: null, error: loadErrorMessage(err, fallback) });
      },
    );
    return () => {
      live = false;
    };
  }, [fetcher, fallback]);

  const reload = useCallback(async () => {
    try {
      const data = await fetcher();
      setSnapshot({ source: fetcher, data, error: null });
    } catch (err) {
      setSnapshot((prev) => ({
        source: fetcher,
        data: prev?.source === fetcher ? prev.data : null,
        error: loadErrorMessage(err, fallback),
      }));
    }
  }, [fetcher, fallback]);

  const setData = useCallback(
    (data: T) => setSnapshot({ source: fetcher, data, error: null }),
    [fetcher],
  );

  const current = snapshot?.source === fetcher ? snapshot : null;
  return { data: current?.data ?? null, error: current?.error ?? null, reload, setData };
}
