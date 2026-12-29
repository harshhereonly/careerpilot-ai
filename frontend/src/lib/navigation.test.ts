import { describe, expect, it } from "vitest";

import { NAV_GROUPS, NAV_ITEMS, navItem, navItemFor } from "@/lib/navigation";

describe("navigation", () => {
  it("has every section the master plan asks for", () => {
    const titles = NAV_ITEMS.map((item) => item.title);
    for (const title of [
      "Dashboard",
      "Internships",
      "Jobs",
      "Saved",
      "Applications",
      "Resumes",
      "Contacts",
      "Companies",
      "Email discovery",
      "Email generator",
      "Cover letters",
      "Review queue",
      "Gmail",
      "Analytics",
      "Settings",
    ]) {
      expect(titles).toContain(title);
    }
  });

  it("has unique links and non-empty groups", () => {
    const hrefs = NAV_ITEMS.map((item) => item.href);
    expect(new Set(hrefs).size).toBe(hrefs.length);
    for (const group of NAV_GROUPS) expect(group.items.length).toBeGreaterThan(0);
  });

  it("finds the active section, including nested paths", () => {
    expect(navItemFor("/dashboard")?.title).toBe("Dashboard");
    expect(navItemFor("/contacts/123")?.title).toBe("Contacts");
    expect(navItemFor("/nowhere")).toBeUndefined();
    expect(navItemFor("/")).toBeUndefined();
    expect(navItemFor("/contactsx")).toBeUndefined();
  });

  it("navItem throws for unknown links", () => {
    expect(navItem("/jobs").title).toBe("Jobs");
    expect(() => navItem("/missing")).toThrow();
  });
});
