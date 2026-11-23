import { describe, expect, it } from "vitest";
import {
  chartWindowLabel,
  chartWindowsFor,
  chartPixelWidth,
  chartBarIndexAtX,
  defaultChartDays,
  isChartWindow,
  isMarketGranularity,
  resolveChartDays,
} from "../../src/features/market/chart-windows";
import {
  formatChartGap,
  isUnexpectedChartGap,
} from "../../src/features/market/chart-gaps";

describe("market chart windows", () => {
  it("defaults daily to five years and hourly to one year", () => {
    expect(defaultChartDays("1d")).toBe(1827);
    expect(defaultChartDays("1h")).toBe(365);
    expect(defaultChartDays("5m")).toBe(1);
  });

  it("keeps minute windows bounded and exposes the longer horizons", () => {
    expect(chartWindowsFor("1m").map((item) => item.days)).toEqual([1, 7, 30]);
    expect(chartWindowsFor("1h").map((item) => item.days)).toContain(365);
    expect(chartWindowsFor("1d").map((item) => item.days)).toContain(1827);
    expect(isChartWindow("1m", 365)).toBe(false);
    expect(isChartWindow("1h", 365)).toBe(true);
    expect(isChartWindow("1d", 1827)).toBe(true);
  });

  it("falls back to the next period default only for an invalid window", () => {
    expect(resolveChartDays("1h", 30)).toBe(30);
    expect(resolveChartDays("1h", 1827)).toBe(365);
    expect(resolveChartDays("1m", 365)).toBe(1);
    expect(resolveChartDays("1d", 1095)).toBe(1095);
  });

  it("labels multi-year windows and recognizes supported periods", () => {
    expect(chartWindowLabel("1d", 1827)).toBe("5 年");
    expect(chartWindowLabel("1h", 365)).toBe("1 年");
    expect(chartWindowLabel("1m", 7)).toBe("1 周");
    expect(isMarketGranularity("1h")).toBe(true);
    expect(isMarketGranularity("2h")).toBe(false);
  });

  it("gives long hourly windows a scrollable pixel width", () => {
    expect(chartPixelWidth(100)).toBe(1000);
    expect(chartPixelWidth(1000)).toBe(8000);
    expect(chartPixelWidth(1827)).toBe(14616);
  });

  it("maps pointer coordinates to the nearest rendered Bar", () => {
    expect(chartBarIndexAtX(0, 8000, 1000)).toBe(0);
    expect(chartBarIndexAtX(12, 8000, 1000)).toBe(1);
    expect(chartBarIndexAtX(4000, 8000, 1000)).toBe(500);
    expect(chartBarIndexAtX(8000, 8000, 1000)).toBe(999);
    expect(chartBarIndexAtX(-10, 8000, 1000)).toBe(0);
  });

  it("does not flag overnight or lunch breaks as chart gaps", () => {
    expect(
      isUnexpectedChartGap(
        "2026-11-16T02:30:00Z",
        "2026-11-16T05:00:00Z",
        "1h",
      ),
    ).toBe(false);
    expect(
      isUnexpectedChartGap(
        "2026-11-16T06:00:00Z",
        "2026-11-17T01:30:00Z",
        "1h",
      ),
    ).toBe(false);
    expect(
      isUnexpectedChartGap(
        "2026-11-16T03:29:00Z",
        "2026-11-16T05:00:00Z",
        "1m",
      ),
    ).toBe(false);
  });

  it("still flags missing bars inside a trading session", () => {
    expect(
      isUnexpectedChartGap(
        "2026-11-16T02:30:00Z",
        "2026-11-16T06:00:00Z",
        "1h",
      ),
    ).toBe(true);
    expect(
      isUnexpectedChartGap(
        "2026-11-16T02:29:00Z",
        "2026-11-16T02:32:00Z",
        "1m",
      ),
    ).toBe(true);
    expect(
      isUnexpectedChartGap(
        "2026-11-13T16:00:00Z",
        "2026-11-17T16:00:00Z",
        "1d",
      ),
    ).toBe(true);
  });

  it("formats long gap durations without thousands of minutes", () => {
    expect(formatChartGap(1800)).toBe("30 分钟");
    expect(formatChartGap(7200)).toBe("2.0 小时");
    expect(formatChartGap(86400 * 5)).toBe("5.0 天");
  });
});
