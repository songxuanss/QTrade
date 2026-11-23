// Intraday monitoring disclosure: desktop + mobile, reload persistence.
// Precondition: collector rebuilt with intraday lag evidence (task 1.2 probe),
// otherwise the freshness lane stays blocked and this verification must fail
// loudly instead of passing on an empty panel.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { chromium, expect } from "@playwright/test";

const identity = JSON.parse(readFileSync("../../.tools/sso-local/state.json"));
const scope = JSON.parse(
  readFileSync("../../.tools/verification-local/budget-scope.json"),
).scope_id;
const collectorEnv = readFileSync("../../.env.collector", "utf8");
const token = collectorEnv
  .match(/^COLLECTOR_SERVICE_TOKEN=(.+)$/m)?.[1]
  ?.trim();
assert(token && token.length >= 32, "collector service token required");
const collector = "http://127.0.0.1:18100";
const browser = await chromium.launch();
const checks = [];
const scheduleId = crypto.randomUUID();
let created = false;

async function login(context) {
  const page = await context.newPage();
  await page.goto("http://127.0.0.1:13000/workspace/data", { timeout: 90000 });
  await page
    .getByRole("textbox", { name: "邮箱", exact: true })
    .fill("qtrade-integration@example.test");
  await page.getByLabel("密码", { exact: true }).fill(identity.password);
  await page.getByRole("button", { name: "登 录", exact: true }).click();
  await page.waitForURL(
    (u) => u.pathname === "/workspace/data" || u.pathname === "/auth/consent",
    { timeout: 90000 },
  );
  if (page.url().includes("/auth/consent"))
    await page.getByRole("button", { name: "同意授权", exact: true }).click();
  await expect(page).toHaveURL("http://127.0.0.1:13000/workspace/data", {
    timeout: 90000,
  });
  await page.getByLabel("切换工作区", { exact: true }).selectOption(scope);
  await page.getByRole("button", { name: "切换", exact: true }).click();
  await expect(page).toHaveURL("http://127.0.0.1:13000/", { timeout: 60000 });
  return page;
}

async function collectorRequest(page, method, path, body) {
  const session = await (
    await page.request.get("http://127.0.0.1:3122/auth/session")
  ).json();
  const actor = session.user_id ?? session.user?.user_id;
  assert(actor, "session actor required");
  const response = await page.request.fetch(collector + path, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      "X-Data-Actor": actor,
      "X-Data-Scope": scope,
      "Content-Type": "application/json",
    },
    data: body ? JSON.stringify(body) : undefined,
  });
  assert(response.ok(), `collector ${method} ${path} -> ${response.status()}`);
  return response.json();
}

try {
  const desktop = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
  });
  const page = await login(desktop);
  const draft = {
    schema_version: 1,
    scope_id: scope,
    schedule_id: scheduleId,
    actor_id: (
      await (
        await page.request.get("http://127.0.0.1:3122/auth/session")
      ).json()
    ).user_id,
    name: `盘中监控 UI 验证 ${Date.now()}`,
    selection: {
      kind: "market",
      source: "mairui.history.bars",
      dataset_kind: "bars",
      granularity: "5m",
      instrument_ids: ["600519.SH"],
    },
    cadence: "intraday",
    interval_minutes: 5,
    timezone: "Asia/Shanghai",
    local_time: "09:30:00",
    lookback_days: 1,
    catchup_days: 1,
    approved_parts: 100,
    approved_credits: 500,
    automation_confirmed: true,
  };
  const record = await collectorRequest(page, "POST", "/v1/schedules", draft);
  created = true;
  await collectorRequest(page, "POST", `/v1/schedules/${scheduleId}/enable`, {
    revision: record.revision,
  });
  await page.goto(
    "http://127.0.0.1:13000/workspace/data?data_view=sources&monitor_view=schedules",
    { timeout: 90000 },
  );
  const panel = page.getByRole("region", { name: "盘中采集监控", exact: true });
  await expect(panel).toBeVisible({ timeout: 150000 });
  await expect(panel).toContainText("600519.SH · 5m");
  await expect(panel).toContainText(/无观察|当前|滞后告警/);
  checks.push("desktop intraday freshness disclosure");
  await page.reload({ timeout: 90000 });
  await expect(panel).toBeVisible({ timeout: 90000 });
  await expect(panel).toContainText("600519.SH · 5m");
  checks.push("desktop reload persistence");
  await desktop.close();

  const mobile = await browser.newContext({
    viewport: { width: 390, height: 844 },
  });
  const mobilePage = await login(mobile);
  await mobilePage.goto(
    "http://127.0.0.1:13000/workspace/data?data_view=sources&monitor_view=schedules",
    { timeout: 90000 },
  );
  const mobilePanel = mobilePage.getByRole("region", {
    name: "盘中采集监控",
    exact: true,
  });
  await expect(mobilePanel).toBeVisible({ timeout: 150000 });
  await expect(mobilePanel).toContainText("600519.SH · 5m");
  checks.push("mobile intraday freshness disclosure");
  await mobile.close();
} finally {
  if (created) {
    try {
      const cleanup = await browser.newContext();
      const page = await login(cleanup);
      const current = await collectorRequest(
        page,
        "GET",
        `/v1/schedules/${scheduleId}`,
      );
      await collectorRequest(
        page,
        "POST",
        `/v1/schedules/${scheduleId}/disable`,
        { revision: current.revision },
      );
      await cleanup.close();
    } catch {
      // Cleanup failure must not mask the verification outcome.
    }
  }
  await browser.close();
}
writeFileSync(
  "../../.tools/verification-local/intraday-status-ui.json",
  JSON.stringify({ checks, at: new Date().toISOString() }, null, 2),
);
console.log(checks.join("\n"));
