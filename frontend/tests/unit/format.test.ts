import { describe, expect, it } from "vitest";

import { formatTime, istDateKey, paiseToInput, rupees, shortTime, toPaise } from "@/lib/format";

describe("money", () => {
  it("formats paise as whole rupees", () => {
    expect(rupees(59900)).toBe("₹599");
    expect(rupees(200000)).toBe("₹2,000");
    expect(rupees(null)).toBe("Not offered");
  });

  it("parses rupee input into paise", () => {
    expect(toPaise("599")).toBe(59900);
    expect(toPaise("₹1,500")).toBe(150000);
    expect(toPaise("399.50")).toBe(39950);
    expect(toPaise("")).toBeNull();
    expect(toPaise("12abc")).toBeNaN();
    expect(toPaise("-5")).toBeNaN();
  });

  it("round-trips through the input format", () => {
    expect(toPaise(paiseToInput(59900))).toBe(59900);
    expect(paiseToInput(null)).toBe("");
  });
});

describe("India time", () => {
  it("shows UTC instants in IST", () => {
    // 04:30 UTC is 10:00 IST
    expect(formatTime("2026-12-01T04:30:00Z")).toMatch(/10:00/);
  });

  it("uses the Indian calendar date", () => {
    // 20:00 UTC on 1 Dec is 01:30 IST on 2 Dec
    expect(istDateKey("2026-12-01T20:00:00Z")).toBe("2026-12-02");
  });

  it("trims seconds from API times", () => {
    expect(shortTime("09:00:00")).toBe("09:00");
    expect(shortTime(null)).toBe("");
  });
});
