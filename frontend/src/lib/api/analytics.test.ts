import { describe, expect, it } from "vitest";

import { percent, weekLabel } from "@/lib/api/analytics";

describe("analytics formatting", () => {
  it("shows no rate when there is nothing to divide by", () => {
    expect(percent(null)).toBe("—");
    expect(percent(0.256)).toBe("26%");
  });
  it("labels a week without shifting it across time zones", () => {
    expect(weekLabel("2026-12-28")).toMatch(/28/);
  });
});
