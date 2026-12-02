// Intraday monitoring disclosure on the parallel QTrade stack:
// desktop + mobile, reload persistence, collector-seeded intraday schedule.
// Precondition: collector running with COLLECTOR_INTRADAY_LAG_SECONDS evidence.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { chromium, expect } from "@playwright/test";

const WEB = process.env.QTRADE_VERIFY_WEB ?? "http://127.0.0.1:13001";
const API = process.env.QTRADE_VERIFY_API ?? "http://127.0.0.1:18001";
const COLLECTOR =
  process.env.QTRADE_VERIFY_COLLECTOR ?? "http://127.0.0.1:18101";
const identity = JSON.parse(readFileSync("../../.tools/sso-local/state.json"));
const collectorEnv = readFileSync("../../.env.collector", "utf8");
const token = collectorEnv
  .match(/^COLLECTOR_SERVICE_TOKEN=(.+)$/m)?.[1]
  ?.trim();
assert(token && token.length >= 32, "collector service token required");
const browser = await chromium.launch();
const checks = [];
const scheduleId = crypto.randomUUID();
let created = false;
let scope = null;
let actor = null;

async function login(context) {
  const page = await context.newPage();
  await page.goto(`${WEB}/workspace/data`, { timeout: 90000 });
  await page
    .getByRole("textbox", { name: "邮箱", exact: true })
    .fill("qtrade-integration@example.test");
  await page.getByLabel("密码", { exact: true }).fill(identity.password);
  await page.getByRole("button", { name: "登 录", exact: true }).click();
  await page.waitForURL(
    (u) =>
      u.pathname.startsWith("/workspace") || u.pathname === "/auth/consent",
    { timeout: 90000 },
  );
  if (page.url().includes("/auth/consent"))
    await page.getByRole("button", { name: "同意授权", exact: true }).click();
  await page.waitForURL((u) => u.pathname.startsWith("/workspace"), {
    timeout: 90000,
  });
  const session = await (await page.request.get(`${API}/auth/session`)).json();
  actor = session.user_id ?? session.user?.user_id;
  scope =
    session.workspace_id ??
    session.workspaces?.[0]?.workspace_id ??
    session.workspace?.workspace_id;
  assert(actor && scope, "session actor and workspace required");
  return page;
}

async function collectorRequest(page, method, path, body) {
  const response = await page.request.fetch(COLLECTOR + path, {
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
    actor_id: actor,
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
  checks.push("intraday schedule created and enabled via collector API");
  await page.goto(
    `${WEB}/workspace/data?data_view=sources&monitor_view=schedules`,
    { timeout: 90000 },
  );
  const panel = page.getByRole("region", { name: "盘中采集监控", exact: true });
  await expect(panel).toBeVisible({ timeout: 180000 });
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
    `${WEB}/workspace/data?data_view=sources&monitor_view=schedules`,
    { timeout: 90000 },
  );
  const mobilePanel = mobilePage.getByRole("region", {
    name: "盘中采集监控",
    exact: true,
  });
  await expect(mobilePanel).toBeVisible({ timeout: 180000 });
  await expect(mobilePanel).toContainText("600519.SH · 5m");
  checks.push("mobile intraday freshness disclosure");
  await mobile.close();
} finally {
  if (created && scope && actor) {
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
        {
          revision: current.revision,
        },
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
