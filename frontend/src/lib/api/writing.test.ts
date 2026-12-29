import { describe, expect, it } from "vitest";

import { DRAFT_STATUS_LABELS, qualitySchema } from "@/lib/api/writing";

describe("writing contracts", () => {
  it("accepts an empty quality object from older drafts", () => {
    expect(qualitySchema.parse({})).toEqual({ score: null, words: 0, issues: [] });
  });
  it("keeps quality issues", () => {
    const parsed = qualitySchema.parse({
      score: 75,
      words: 120,
      issues: [{ code: "no_ask", severity: "warning", message: "Ask something." }],
    });
    expect(parsed.issues[0]?.code).toBe("no_ask");
  });
  it("labels every draft status", () => {
    expect(Object.keys(DRAFT_STATUS_LABELS)).toEqual([
      "draft",
      "pending_review",
      "approved",
      "rejected",
      "sending",
      "sent",
      "failed",
      "cancelled",
    ]);
  });
});
