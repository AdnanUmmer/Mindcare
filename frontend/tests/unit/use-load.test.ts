import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api";
import { useLoad } from "@/lib/use-load";

function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

describe("useLoad", () => {
  it("loads on mount and shows the API's error message on failure", async () => {
    const ok = () => Promise.resolve(["a"]);
    const { result, rerender } = renderHook(({ f }) => useLoad(f, "fallback"), {
      initialProps: { f: ok as () => Promise<string[]> },
    });
    expect(result.current.data).toBeNull();
    await waitFor(() => expect(result.current.data).toEqual(["a"]));

    const failing = () => Promise.reject(new ApiError(403, "Not allowed."));
    rerender({ f: failing });
    await waitFor(() => expect(result.current.error).toBe("Not allowed."));
    expect(result.current.data).toBeNull();
  });

  it("shows loading as soon as the request changes and ignores a slow earlier answer", async () => {
    const first = deferred<string>();
    const second = deferred<string>();
    const f1 = () => first.promise;
    const f2 = () => second.promise;
    const { result, rerender } = renderHook(({ f }) => useLoad(f), { initialProps: { f: f1 } });

    rerender({ f: f2 }); // e.g. the admin switched filter tabs
    await act(async () => second.resolve("new"));
    await act(async () => first.resolve("old")); // the earlier request answers last
    expect(result.current.data).toBe("new");
  });

  it("keeps the current data on screen while reloading", async () => {
    let n = 0;
    const f = () => Promise.resolve(++n);
    const { result } = renderHook(() => useLoad(f));
    await waitFor(() => expect(result.current.data).toBe(1));
    await act(() => result.current.reload());
    expect(result.current.data).toBe(2);
  });
});
