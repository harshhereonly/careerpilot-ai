import { describe, expect, it } from "vitest";

import { CANCEL_REASONS, CLASSIFICATIONS, gmailStatusSchema } from "@/lib/api/gmail";

describe("gmail contracts", () => {
  it("parses the status the API returns", () => {
    const status = gmailStatusSchema.parse({
      configured: true,
      status: "connected",
      email: "me@gmail.com",
      scopes: ["https://www.googleapis.com/auth/gmail.send"],
      last_synced_at: null,
      sent_today: 2,
      daily_limit: 10,
      hard_cap: 25,
      sending_paused: false,
      follow_up_delay_days: 5,
      max_follow_ups: 2,
    });
    expect(status.daily_limit).toBe(10);
  });
  it("labels every classification and cancel reason the server uses", () => {
    expect(Object.keys(CLASSIFICATIONS).sort()).toEqual([
      "bounce",
      "negative",
      "other",
      "out_of_office",
      "positive",
      "referral",
      "unsubscribe",
    ]);
    for (const reason of [
      "reply",
      "rejection",
      "unsubscribe",
      "bounce",
      "do_not_contact",
      "limit",
    ]) {
      expect(CANCEL_REASONS[reason]).toBeTruthy();
    }
  });
});
