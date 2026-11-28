import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, parseError, readCookie } from "@/lib/api";

function jsonResponse(status: number, body: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => vi.unstubAllGlobals());

describe("readCookie", () => {
  it("finds a cookie among others and decodes it", () => {
    expect(readCookie("csrftoken", "a=1; csrftoken=abc%3D; b=2")).toBe("abc=");
    expect(readCookie("missing", "a=1")).toBeNull();
  });
});

describe("parseError", () => {
  it("uses detail as the message", () => {
    const err = parseError(400, { detail: "That code didn't work." });
    expect(err.message).toBe("That code didn't work.");
    expect(err.fields).toEqual({});
  });

  it("collects field errors, including nested lists", () => {
    const err = parseError(400, {
      email: ["Enter a valid email address."],
      password: { password: ["Too short.", "Too common."] },
    });
    expect(err.fields).toEqual({
      email: ["Enter a valid email address."],
      password: ["Too short.", "Too common."],
    });
    expect(err.message).toBe("Please check the highlighted fields.");
  });

  it("falls back to a friendly message by status", () => {
    expect(parseError(429, null).message).toMatch(/wait/);
    expect(parseError(500, null).message).toMatch(/Something went wrong/);
    expect(parseError(0, null).message).toMatch(/couldn't reach/);
  });
});

describe("api()", () => {
  it("sends the CSRF token on POST, fetching the cookie first if needed", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        calls.push({ url, init });
        if (url.endsWith("/auth/csrf/")) {
          document.cookie = "csrftoken=tok123; path=/";
          return new Response(null, { status: 204 });
        }
        return jsonResponse(200, { ok: true });
      }),
    );

    await api("/auth/login/", { method: "POST", body: { identifier: "x", password: "y" } });

    expect(calls[0]!.url).toBe("/api/v1/auth/csrf/");
    const post = calls[1]!;
    expect(post.url).toBe("/api/v1/auth/login/");
    const headers = post.init!.headers as Record<string, string>;
    expect(headers["X-CSRFToken"]).toBe("tok123");
    expect(headers["Content-Type"]).toBe("application/json");
    expect(post.init!.credentials).toBe("same-origin");
  });

  it("does not send a CSRF token on GET", async () => {
    const fetchMock = vi.fn(async () => jsonResponse(200, []));
    vi.stubGlobal("fetch", fetchMock);
    await api("/catalog/languages/");
    const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect((init.headers as Record<string, string>)["X-CSRFToken"]).toBeUndefined();
  });

  it("leaves the multipart boundary to the browser for uploads", async () => {
    document.cookie = "csrftoken=t; path=/";
    const fetchMock = vi.fn(async () => jsonResponse(201, {}));
    vi.stubGlobal("fetch", fetchMock);
    const form = new FormData();
    form.append("doc_type", "degree");
    await api("/doctor/documents/", { method: "POST", body: form });
    const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect(init.body).toBe(form);
    expect((init.headers as Record<string, string>)["Content-Type"]).toBeUndefined();
  });

  it("throws ApiError with fields for a 400", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(400, { phone: ["Bad number."] })),
    );
    const err = await api("/catalog/languages/").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(400);
    expect((err as ApiError).fields.phone).toEqual(["Bad number."]);
  });

  it("returns undefined for 204", async () => {
    document.cookie = "csrftoken=t; path=/";
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(null, { status: 204 })),
    );
    await expect(api("/auth/logout/", { method: "POST" })).resolves.toBeUndefined();
  });

  it("turns a network failure into a friendly ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );
    const err = (await api("/auth/me/").catch((e: unknown) => e)) as ApiError;
    expect(err.status).toBe(0);
    expect(err.message).toMatch(/couldn't reach/);
  });
});
