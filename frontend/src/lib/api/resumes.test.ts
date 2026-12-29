import { describe, expect, it } from "vitest";

import { checkFile, formatBytes } from "@/lib/api/resumes";

const file = (name: string, size: number) => new File([new Uint8Array(size)], name);

describe("resume file checks", () => {
  it("accepts PDF and DOCX within the size limit", () => {
    expect(checkFile(file("cv.pdf", 1000))).toBeNull();
    expect(checkFile(file("CV.DOCX", 1000))).toBeNull();
  });
  it("rejects other types, empty and oversized files", () => {
    expect(checkFile(file("cv.doc", 1000))).toMatch(/PDF/);
    expect(checkFile(file("cv.pdf", 0))).toMatch(/empty/);
    expect(checkFile(file("cv.pdf", 6 * 1024 * 1024))).toMatch(/5 MB/);
  });
  it("formats sizes", () => {
    expect(formatBytes(null)).toBe("–");
    expect(formatBytes(500)).toBe("500 B");
    expect(formatBytes(2048)).toBe("2 KB");
    expect(formatBytes(3 * 1024 * 1024)).toBe("3.0 MB");
  });
});
