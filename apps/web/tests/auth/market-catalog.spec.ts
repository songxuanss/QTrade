import { expect, test } from "@playwright/test";

test("published datasets are selectable without a watchlist or typed code", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/workspace/market");
  await expect(page.getByRole("heading", { name: "市场终端" })).toBeVisible();
  const catalog = page.getByRole("region", { name: "已下载数据列表" });
  await expect(catalog.getByText("MOCK:ABC", { exact: true })).toBeVisible();
  // Periods are availability tags now, not navigation actions: the stock
  // entry opens the chart and period switching happens inside it.
  await expect(catalog.getByText("1 分钟", { exact: true })).toBeVisible();
  await expect(catalog.getByRole("link", { name: /1 分钟/ })).toHaveCount(0);
  await catalog.getByRole("button", { name: /查看 MOCK:ABC/ }).click();
  await expect(page.locator("#market-chart-heading")).toContainText("MOCK:ABC");
  // The fixture only publishes 1m for MOCK:ABC, so the daily-first fallback
  // lands on 1m with its bounded 1-day default window.
  await expect(
    page.locator("[aria-label='图表周期'] button[aria-pressed='true']"),
  ).toHaveText("1m");
  await expect(
    page.locator("[aria-label='显示范围'] button[aria-pressed='true']"),
  ).toHaveText("1 日");
  await expect(
    page.locator("p.data-footnote", { hasText: "查询窗口" }),
  ).toContainText("查询窗口 1 日");
  await expect(page.locator(".market-chart svg")).toBeVisible();
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth),
  ).toBe(true);
  // The open chart lives in the URL so refresh and SSO return restore it.
  await expect(page).toHaveURL(/instrument=MOCK%3AABC/);
  await expect(page).toHaveURL(/granularity=1m/);
  await expect(page).toHaveURL(/days=1/);
  await page.reload();
  await expect(page.locator("#market-chart-heading")).toContainText("MOCK:ABC");
  await expect(
    page.locator("[aria-label='图表周期'] button[aria-pressed='true']"),
  ).toHaveText("1m");
  await expect(
    page.locator("[aria-label='显示范围'] button[aria-pressed='true']"),
  ).toHaveText("1 日");
  // An explicit window choice survives refresh too.
  await page
    .locator("[aria-label='显示范围'] button", { hasText: /^1 周$/ })
    .click();
  await expect(page).toHaveURL(/days=7/);
  await page.reload();
  await expect(
    page.locator("[aria-label='显示范围'] button[aria-pressed='true']"),
  ).toHaveText("1 周");
  // Closing the chart removes its state from the URL.
  await page.getByRole("button", { name: "关闭图表" }).click();
  await expect(page).toHaveURL(/\/workspace\/market$/);
  await catalog.getByRole("button", { name: /查看 MOCK:ABC/ }).click();
  await expect(page.locator("#market-chart-heading")).toContainText("MOCK:ABC");
  // The fixture fails 1h chart queries; the unavailable state must stay
  // explainable instead of silently showing an empty chart.
  await page
    .locator("[aria-label='图表周期'] button", { hasText: /^1h$/ })
    .click();
  await expect(page.locator(".market-chart-state.error")).toContainText(
    "行情服务暂时不可用",
  );
});
