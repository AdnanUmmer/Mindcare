import { describe, expect, it } from "vitest";

import { afterLogin, gateFor, safeNext } from "@/lib/routing";
import type { Me, Role } from "@/lib/types";

function me(role: Role, mfa: Partial<Me> = {}): Me {
  return {
    id: "u1",
    role,
    email: "",
    phone: "",
    full_name: "",
    display_name: "",
    mfa_required: role !== "client",
    mfa_enrolled: true,
    mfa_verified: true,
    email_verified: true,
    date_of_birth: null,
    sex: "",
    ...mfa,
  };
}

describe("gateFor (permission routing, mirrors backend IsVerified + role checks)", () => {
  it("sends signed-out users to login", () => {
    expect(gateFor(null, ["client"])).toBe("/login");
  });

  it.each<Role>(["doctor", "admin"])("forces %s without an authenticator to set one up", (role) => {
    expect(gateFor(me(role, { mfa_enrolled: false, mfa_verified: false }), [role])).toBe(
      "/mfa/setup",
    );
  });

  it.each<Role>(["client", "doctor", "admin"])(
    "asks an enrolled %s who hasn't entered a code to verify",
    (role) => {
      expect(gateFor(me(role, { mfa_verified: false }), [role])).toBe("/mfa/verify");
    },
  );

  it("lets a client without MFA in (MFA is optional for clients)", () => {
    expect(
      gateFor(me("client", { mfa_required: false, mfa_enrolled: false, mfa_verified: false }), [
        "client",
      ]),
    ).toBeNull();
  });

  it.each<[Role, Role, string]>([
    ["client", "admin", "/doctors"],
    ["client", "doctor", "/doctors"],
    ["doctor", "admin", "/doctor"],
    ["doctor", "client", "/doctor"],
    ["admin", "client", "/admin/doctors"],
    ["admin", "doctor", "/admin/doctors"],
  ])("sends a %s away from %s pages to their own home", (role, page, home) => {
    expect(gateFor(me(role), [page])).toBe(home);
  });

  it("lets each role into its own pages", () => {
    for (const role of ["client", "doctor", "admin"] as Role[]) {
      expect(gateFor(me(role), [role])).toBeNull();
    }
  });
});

describe("afterLogin", () => {
  it("routes by MFA state then role", () => {
    expect(afterLogin({ role: "doctor", mfa_required: true, mfa_enrolled: false })).toBe(
      "/mfa/setup",
    );
    expect(afterLogin({ role: "admin", mfa_required: true, mfa_enrolled: true })).toBe(
      "/mfa/verify",
    );
    expect(afterLogin({ role: "client", mfa_required: false, mfa_enrolled: true })).toBe(
      "/mfa/verify",
    );
    expect(afterLogin({ role: "client", mfa_required: false, mfa_enrolled: false })).toBe(
      "/doctors",
    );
  });
});

describe("safeNext (no open redirects after login)", () => {
  it.each(["https://evil.test", "//evil.test", "/\\evil.test", "javascript:alert(1)", ""])(
    "rejects %s",
    (value) => {
      expect(safeNext(value)).toBeNull();
    },
  );

  it("keeps local paths", () => {
    expect(safeNext("/doctor/availability")).toBe("/doctor/availability");
  });
});
