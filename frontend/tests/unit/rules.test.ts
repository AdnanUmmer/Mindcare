import { describe, expect, it } from "vitest";

import { fromDisplay, toDisplay } from "@/app/admin/settings/settings";
import { addDays, addMonths, dayTimes, monthGrid } from "@/components/slot-calendar";
import { EMPTY_FILTERS, friendlyWhen, groupByDay, lowestFee, searchBody } from "@/lib/directory";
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
  const base = { ...EMPTY_FILTERS, languages: ["hi"] };

  it("sends only the filters that are set, plus type and order", () => {
    expect(searchBody(base)).toEqual({ languages: ["hi"], session_type: "any", sort: "soonest" });
    expect(searchBody(EMPTY_FILTERS)).toEqual({ session_type: "any", sort: "soonest" });
  });

  it("converts the fee to paise and passes the other filters through", () => {
    expect(
      searchBody({
        ...base,
        specialty: "anxiety",
        gender: "female",
        session_type: "video",
        max_fee: "800",
        available_on: "2026-12-03",
        sort: "rating",
      }),
    ).toEqual({
      languages: ["hi"],
      session_type: "video",
      sort: "rating",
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

describe("doctor cards", () => {
  const doctor = (video: number | null, chat: number | null) =>
    ({ fee_video_paise: video, fee_chat_paise: chat }) as Parameters<typeof lowestFee>[0];

  it("shows the cheaper of video and chat as the 'from' price", () => {
    expect(lowestFee(doctor(59900, 39900))).toEqual({ paise: 39900, type: "chat" });
    expect(lowestFee(doctor(59900, null))).toEqual({ paise: 59900, type: "video" });
    expect(lowestFee(doctor(null, null))).toBeNull();
  });

  it("says today and tomorrow in India time", () => {
    const now = new Date("2026-12-01T06:00:00Z"); // 11:30 am IST, 1 Dec
    expect(friendlyWhen("2026-12-01T10:30:00Z", now)).toBe("Today, 4:00 pm");
    expect(friendlyWhen("2026-12-01T19:30:00Z", now)).toBe("Tomorrow, 1:00 am"); // 2 Dec IST
    expect(friendlyWhen("2026-12-07T04:30:00Z", now)).toMatch(/^Mon,? 7 Dec, 10:00 am$/);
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

describe("slot calendar", () => {
  it("lays a month out from Monday and pads the last week", () => {
    const grid = monthGrid("2026-12"); // 1 Dec 2026 is a Tuesday
    expect(grid.slice(0, 2)).toEqual([null, "2026-12-01"]);
    expect(grid.length % 7).toBe(0);
    expect(grid.filter(Boolean)).toHaveLength(31);
  });

  it("moves across month and year ends", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addMonths("2026-12", 1)).toBe("2027-01");
    expect(addMonths("2027-01", -1)).toBe("2026-12");
  });

  it("merges free and booked times of a day in order", () => {
    const free = ["2026-12-15T05:30:00Z", "2026-12-15T04:30:00Z", "2026-12-16T04:30:00Z"];
    const taken = ["2026-12-15T06:30:00Z"];
    expect(dayTimes("2026-12-15", free, taken)).toEqual([
      { at: "2026-12-15T04:30:00Z", free: true },
      { at: "2026-12-15T05:30:00Z", free: true },
      { at: "2026-12-15T06:30:00Z", free: false },
    ]);
  });
});
