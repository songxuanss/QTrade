/** Shared display formatters: explicit Asia/Shanghai zone and Intl numbers. */

const percent = new Intl.NumberFormat("zh-CN", {
  style: "percent",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const twoDecimals = new Intl.NumberFormat("zh-CN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const dateTime = new Intl.DateTimeFormat("zh-CN", {
  dateStyle: "medium",
  timeStyle: "medium",
  timeZone: "Asia/Shanghai",
});

export function formatPercent(fraction: number): string {
  return percent.format(fraction);
}

export function formatNumber(value: number): string {
  return twoDecimals.format(value);
}

export function formatDateTimeCST(value: string | number | Date): string {
  return dateTime.format(new Date(value));
}
