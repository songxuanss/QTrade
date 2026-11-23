import type { MarketGranularity } from "./chart-windows";

const daySeconds: Record<MarketGranularity, number> = {
  "1m": 60,
  "5m": 300,
  "15m": 900,
  "30m": 1800,
  "1h": 3600,
  "1d": 86400,
};

const shanghai = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

function localParts(timestamp: string) {
  const parts = Object.fromEntries(
    shanghai
      .formatToParts(new Date(timestamp))
      .filter((part) => part.type !== "literal")
      .map((part) => [part.type, Number(part.value)]),
  );
  return {
    date: `${parts.year}-${parts.month}-${parts.day}`,
    seconds: parts.hour * 3600 + parts.minute * 60 + parts.second,
  };
}

export function isUnexpectedChartGap(
  previous: string,
  current: string,
  granularity: MarketGranularity,
): boolean {
  const elapsed = (Date.parse(current) - Date.parse(previous)) / 1000;
  if (granularity === "1d") return elapsed > daySeconds[granularity] * 3;

  const left = localParts(previous);
  const right = localParts(current);
  if (left.date !== right.date) return false;

  const lunchStart = 11 * 3600 + 30 * 60;
  const lunchEnd = 13 * 3600;
  const adjusted =
    left.seconds <= lunchStart && right.seconds >= lunchEnd
      ? elapsed - (lunchEnd - lunchStart)
      : elapsed;
  return adjusted > daySeconds[granularity] * 1.5;
}

export function formatChartGap(elapsed: number): string {
  if (elapsed < 3600) return `${Math.round(elapsed / 60)} 分钟`;
  if (elapsed < 86400) return `${(elapsed / 3600).toFixed(1)} 小时`;
  return `${(elapsed / 86400).toFixed(1)} 天`;
}
