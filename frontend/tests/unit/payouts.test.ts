import { describe, expect, it } from "vitest";

import { lastWeekStart, mondayOf } from "@/app/admin/reports/reports";
import { signedRupees, weekLabel } from "@/app/doctor/earnings/earnings";

describe("statement weeks (Monday to Sunday)", () => {
  it("finds the Monday of any day", () => {
    expect(mondayOf("2026-01-05")).toBe("2026-01-05"); // Monday
    expect(mondayOf("2026-01-11")).toBe("2026-01-05"); // Sunday
    expect(mondayOf("2026-01-12")).toBe("2026-01-12");
  });

  it("defaults to the last completed week", () => {
    expect(lastWeekStart("2026-01-14")).toBe("2026-01-05");
    expect(lastWeekStart("2026-01-12")).toBe("2026-01-05");
  });

  it("labels a week by its dates", () => {
    expect(weekLabel("2026-01-05")).toBe("5 to 11 Jan 2026");
    expect(weekLabel("2025-12-29")).toBe("29 to 4 Jan 2026");
  });
});

describe("money", () => {
  it("shows adjustments that take money back with a minus sign", () => {
    expect(signedRupees(51000)).toBe("₹510");
    expect(signedRupees(-34000)).toBe("−₹340");
  });
});
