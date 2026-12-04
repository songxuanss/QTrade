import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { wallClockToUtcIso } from "./datetime";

describe("wallClockToUtcIso", () => {
  const originalTz = process.env.TZ;
  beforeEach(() => {
    process.env.TZ = "Asia/Shanghai";
  });
  afterEach(() => {
    process.env.TZ = originalTz;
  });

  it("keeps the browser wall-clock meaning instead of the server zone", () => {
    expect(wallClockToUtcIso("2026-11-25T00:00")).toBe(
      "2026-11-24T16:00:00.000Z",
    );
    // The dataset end 2026-12-02T16:00Z is shown as 2026-12-03T00:00 local;
    // converting it back must land exactly on the dataset boundary.
    expect(wallClockToUtcIso("2026-12-03T00:00")).toBe(
      "2026-12-02T16:00:00.000Z",
    );
  });

  it("is idempotent for values already carrying a zone", () => {
    expect(wallClockToUtcIso("2026-12-02T16:00:00.000Z")).toBe(
      "2026-12-02T16:00:00.000Z",
    );
  });
});
