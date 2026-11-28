import { describe, expect, it } from "vitest";

import { fromDisplay, toDisplay } from "@/app/admin/settings/settings";
import { groupByDay } from "@/app/client/doctors/[id]/doctor-detail";
import { searchBody } from "@/app/client/search/search";
import { ALLOWED_BODIES, requiredDocuments } from "@/lib/labels";
import { actionsFor } from "@/lib/verification";

describe("doctor rules mirror the backend", () => {
  it("requires a registration certificate only where a register exists", () => {
    expect(requiredDocuments("psychologist")).toContain("registration_certificate");
    expect(requiredDocuments("psychiatrist")).toContain("registration_certificate");
    expect(requiredDocuments("counsellor")).not.toContain("registration_certificate");
    for (const t of ["psychologist", "psychiatrist", "counsellor"] as const) {
      expect(requiredDocuments(t)).toEqual(
        expect.arrayContaining(["degree", "government_id", "photo"]),
      );
    }
  });

  it("offers only the registration bodies each profession may use", () => {
    expect(ALLOWED_BODIES.psychologist).toEqual(["rci"]);
    expect(ALLOWED_BODIES.psychiatrist).toEqual(["nmc", "state_council"]);
  });

  it("offers admins only the verification actions the state machine allows", () => {
    expect(actionsFor("submitted")).toEqual(["approve", "request-reupload", "reject"]);
    expect(actionsFor("approved")).toEqual(["suspend"]);
    expect(actionsFor("suspended")).toEqual(["reinstate"]);
    expect(actionsFor("draft")).toEqual([]);
    expect(actionsFor("rejected")).toEqual([]); // rejection is final
    expect(actionsFor("reupload_requested")).toEqual([]);
  });
});

describe("search", () => {
  const base = {
    languages: ["hi"],
    specialty: "",
    gender: "any" as const,
    session_type: "video" as const,
    max_fee: "",
    available_on: "",
  };

  it("sends only the filters that are set", () => {
    expect(searchBody(base)).toEqual({ languages: ["hi"], session_type: "video" });
  });

  it("converts the fee to paise and passes the other filters through", () => {
    expect(
      searchBody({
        ...base,
        specialty: "anxiety",
        gender: "female",
        max_fee: "800",
        available_on: "2026-12-03",
      }),
    ).toEqual({
      languages: ["hi"],
      session_type: "video",
      specialty: "anxiety",
      gender: "female",
      max_fee_paise: 80000,
      available_on: "2026-12-03",
    });
  });

  it("drops a fee it can't read rather than sending null", () => {
    expect(searchBody({ ...base, max_fee: "lots" })).not.toHaveProperty("max_fee_paise");
  });
});

describe("slots", () => {
  it("groups by India date, not UTC date", () => {
    const groups = groupByDay([
      "2026-12-01T04:30:00Z", // 10:00 IST, 1 Dec
      "2026-12-01T19:30:00Z", // 01:00 IST, 2 Dec
      "2026-12-02T04:30:00Z", // 10:00 IST, 2 Dec
    ]);
    expect(groups.map(([day, times]) => [day, times.length])).toEqual([
      ["2026-12-01", 1],
      ["2026-12-02", 2],
    ]);
  });
});

describe("admin settings units", () => {
  it("shows rupees and percentages, sends paise and basis points", () => {
    expect(toDisplay("rupees", 59900)).toBe("599");
    expect(toDisplay("percent", 1500)).toBe("15");
    expect(fromDisplay("rupees", "599")).toBe(59900);
    expect(fromDisplay("percent", "12.5")).toBe(1250);
    expect(fromDisplay("hours", "24")).toBe(24);
  });

  it("rejects input that isn't a plain number", () => {
    expect(fromDisplay("percent", "")).toBeNaN();
    expect(fromDisplay("rupees", "-1")).toBeNaN();
    expect(fromDisplay("minutes", "1e3")).toBeNaN();
  });
});
