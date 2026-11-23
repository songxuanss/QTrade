export const marketGranularities = [
  "1m",
  "5m",
  "15m",
  "30m",
  "1h",
  "1d",
] as const;

export type MarketGranularity = (typeof marketGranularities)[number];

export type ChartWindow = {
  days: number;
  label: string;
};

const windows: Record<MarketGranularity, readonly ChartWindow[]> = {
  "1m": [
    { days: 1, label: "1 日" },
    { days: 7, label: "1 周" },
    { days: 30, label: "1 月" },
  ],
  "5m": [
    { days: 1, label: "1 日" },
    { days: 7, label: "1 周" },
    { days: 30, label: "1 月" },
  ],
  "15m": [
    { days: 1, label: "1 日" },
    { days: 7, label: "1 周" },
    { days: 30, label: "1 月" },
  ],
  "30m": [
    { days: 1, label: "1 日" },
    { days: 7, label: "1 周" },
    { days: 30, label: "1 月" },
  ],
  "1h": [
    { days: 1, label: "1 日" },
    { days: 7, label: "1 周" },
    { days: 30, label: "1 月" },
    { days: 90, label: "3 月" },
    { days: 180, label: "6 月" },
    { days: 365, label: "1 年" },
  ],
  "1d": [
    { days: 1, label: "1 日" },
    { days: 7, label: "1 周" },
    { days: 30, label: "1 月" },
    { days: 365, label: "1 年" },
    { days: 1095, label: "3 年" },
    { days: 1827, label: "5 年" },
  ],
};

export function isMarketGranularity(value: string): value is MarketGranularity {
  return marketGranularities.includes(value as MarketGranularity);
}

export function chartWindowsFor(
  granularity: MarketGranularity,
): readonly ChartWindow[] {
  return windows[granularity];
}

export function defaultChartDays(granularity: MarketGranularity): number {
  if (granularity === "1d") return 1827;
  if (granularity === "1h") return 365;
  return 1;
}

export function isChartWindow(
  granularity: MarketGranularity,
  days: number,
): boolean {
  return windows[granularity].some((item) => item.days === days);
}

export function resolveChartDays(
  granularity: MarketGranularity,
  days: number,
): number {
  return isChartWindow(granularity, days)
    ? days
    : defaultChartDays(granularity);
}

export function chartWindowLabel(
  granularity: MarketGranularity,
  days: number,
): string {
  return (
    windows[granularity].find((item) => item.days === days)?.label ??
    `${days} 天`
  );
}

export function chartPixelWidth(barCount: number): number {
  return Math.max(1000, barCount * 8);
}

export function chartBarIndexAtX(
  x: number,
  width: number,
  barCount: number,
): number {
  if (!Number.isFinite(x) || width <= 0 || barCount <= 0) return 0;
  return Math.max(
    0,
    Math.min(barCount - 1, Math.floor((x / width) * barCount)),
  );
}
