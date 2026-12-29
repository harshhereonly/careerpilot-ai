import { describe, expect, it } from "vitest";

import { EMPTY_FORM, toCaptureBody, validate } from "./capture";
import { isSession, needsRefresh } from "./session";

describe("capture form", () => {
  it("sends only what was typed", () => {
    const body = toCaptureBody({ ...EMPTY_FORM, full_name: "  Ana Diaz ", company_name: "Acme", tags: "warm, fair, warm,," });
    expect(body).toEqual({ full_name: "Ana Diaz", company_name: "Acme", tags: ["warm", "fair"] });
  });
  it("validates the basics", () => {
    expect(validate(EMPTY_FORM)).toMatch(/name/);
    expect(validate({ ...EMPTY_FORM, full_name: "A", email: "nope" })).toMatch(/email/);
    expect(validate({ ...EMPTY_FORM, full_name: "A", profile_url: "linkedin.com/in/x" })).toMatch(/https/);
    expect(validate({ ...EMPTY_FORM, full_name: "A", email: "a@b.io" })).toBeNull();
  });
});

describe("session", () => {
  it("recognises a session and when to refresh it", () => {
    const session = { access_token: "a", refresh_token: "r", expires_at: 1000 };
    expect(isSession(session)).toBe(true);
    expect(isSession({ access_token: "a" })).toBe(false);
    expect(needsRefresh(session, 950)).toBe(true);
    expect(needsRefresh(session, 500)).toBe(false);
  });
});
