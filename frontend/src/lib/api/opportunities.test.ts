import { describe, expect, it } from "vitest";

import { APPLICATION_STATUSES, statusLabel } from "@/lib/api/applications";
import { formatPay, timeAgo } from "@/lib/api/opportunities";

describe("listing helpers", () => {
  it("formats pay only when the listing states it", () => {
    expect(
      formatPay({ salary_min: null, salary_max: null, salary_currency: null, salary_period: null }),
    ).toBeNull();
    expect(
      formatPay({
        salary_min: 1000,
        salary_max: 2000,
        salary_currency: "EUR",
        salary_period: "month",
      }),
    ).toMatch(/^EUR 1,?000–2,?000 \/ month$/);
  });
  it("describes posting age", () => {
    expect(timeAgo(null)).toBeNull();
    expect(timeAgo(new Date().toISOString())).toBe("today");
    expect(timeAgo(new Date(Date.now() - 3 * 86_400_000).toISOString())).toBe("3 days ago");
  });
  it("has the ten application statuses from the plan", () => {
    expect(APPLICATION_STATUSES).toHaveLength(10);
    expect(statusLabel("interview_scheduled")).toBe("Interview scheduled");
    expect(statusLabel("unknown")).toBe("unknown");
  });
});
