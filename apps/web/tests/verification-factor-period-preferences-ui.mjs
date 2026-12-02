/** Real authenticated workspace drafts; never submits a download or changes RAW. */
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { chromium, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const read = (p) => JSON.parse(readFileSync(`../../.tools/${p}`));
const scope = read("verification-local/budget-scope.json").scope_id;
const baseline = process.argv.includes("--baseline");
const readerMode = process.argv.includes("--reader");
assert(!baseline || !readerMode);
const namespace = `collection-preferences${baseline ? "-baseline" : readerMode ? "-reader" : ""}`;
const reportFile = `../../.tools/verification-local/review/${namespace}.json`;
const origin = "http://127.0.0.1:13000";
const root = `http://127.0.0.1:3122/api/v1/workspaces/${scope}/data/collector`;
const report = {
  passed: false,
  scope_id: scope,
  checks: [],
  integration:
    "real SSO/UI/API/Postgres drafts and collector preview; no download submitted",
};
const persist = () =>
  writeFileSync(reportFile, JSON.stringify(report, null, 2), { mode: 0o600 });
const browser = await chromium.launch();
let page, previous, session;
const secrets = [];
const draft = {
  schema_version: 1,
  dataset_kind: "bars",
  source: "mairui.pro.bars",
  granularity: "5m",
  first: "2025-09-01",
  last: "2025-09-05",
  instruments: "601288.SH",
  snapshot_id: null,
  fields: ["pe_ttm", "roe_ttm"],
  mode: "missing",
};
try {
  report.phase = "login";
  persist();
  const identity = readerMode
    ? read("verification-local/approver.json")
    : read("sso-local/state.json");
  secrets.push(identity.password);
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
  });
  page = await context.newPage();
  page.setDefaultTimeout(30000);
  await page.goto(origin + "/workspace/data", { timeout: 90000 });
  await page
    .getByRole("textbox", { name: "邮箱", exact: true })
    .fill(readerMode ? identity.email : "qtrade-integration@example.test");
  await page.getByLabel("密码", { exact: true }).fill(identity.password);
  await page.getByRole("button", { name: "登 录", exact: true }).click();
  await page.waitForURL(
    (u) => ["/workspace/data", "/auth/consent"].includes(u.pathname),
    { timeout: 90000 },
  );
  if (new URL(page.url()).pathname === "/auth/consent")
    await page.getByRole("button", { name: "同意授权", exact: true }).click();
  await expect(page.getByLabel("切换工作区", { exact: true })).toBeVisible({
    timeout: 90000,
  });
  await page.getByLabel("切换工作区", { exact: true }).selectOption(scope);
  await page.getByRole("button", { name: "切换", exact: true }).click();
  await expect(page).toHaveURL(origin + "/", { timeout: 60000 });
  session = await (
    await page.request.get("http://127.0.0.1:3122/auth/session")
  ).json();
  secrets.push(session.csrf_token);
  const headers = { "X-CSRF-Token": session.csrf_token };
  const current = await page.request.get(root + "/preferences");
  assert.equal(current.status(), 200);
  previous = await current.json();
  // Backup before mutation permits recovery even if a test process is interrupted.
  writeFileSync(
    `../../.tools/verification-local/review/${namespace}-draft-backup.json`,
    JSON.stringify(previous),
    { mode: 0o600 },
  );
  const panel = page.locator("#independent-collector");
  const open = async () => {
    await page.goto(origin + "/workspace/data?collect_view=create", {
      timeout: 90000,
    });
    await expect(panel).toBeVisible({ timeout: 90000 });
  };
  if (readerMode) {
    report.phase = "read role restrictions";
    await open();
    await expect(
      panel.getByRole("button", { name: "保存选择", exact: true }),
    ).toHaveCount(0);
    const denied = await page.request.put(root + "/preferences", {
      headers,
      data: draft,
    });
    assert.equal(denied.status(), 403);
    assert.deepEqual(
      await (await page.request.get(root + "/preferences")).json(),
      previous,
    );
    report.checks.push(
      "reader has no save control; forged PUT rejected; own draft unchanged",
    );
  } else {
    report.phase = "seed explicit minute draft";
    assert.equal(
      (
        await page.request.put(root + "/preferences", { headers, data: draft })
      ).status(),
      200,
    );
    await open();
    // Use the source exposed by the deployed catalogue, rather than guessing aliases.
    const sourceSelect = panel.getByLabel("采集数据来源", { exact: true });
    const proSource = await sourceSelect
      .locator("option")
      .evaluateAll(
        (options) =>
          options
            .map((o) => ({ value: o.value, text: o.textContent }))
            .find(
              (o) =>
                /pro/i.test(o.value) && !o.text.includes("已保存来源不可用"),
            )?.value,
      );
    assert(proSource, "configured Pro source must be visible");
    await sourceSelect.selectOption(proSource);
    await panel.getByLabel("独立采集周期", { exact: true }).selectOption("5m");
    await panel.getByRole("button", { name: "保存选择", exact: true }).click();
    await expect(panel).toContainText("已为当前用户和工作空间保存选择");
    const savedBars = await (
      await page.request.get(root + "/preferences")
    ).json();
    const jobsBefore = (await (await page.request.get(root + "/jobs")).json())
      .map((job) => job.job_id)
      .sort();
    assert.equal(savedBars.granularity, "5m");
    await open();
    await expect(panel.getByLabel("独立采集周期", { exact: true })).toHaveValue(
      "5m",
    );
    await expect(sourceSelect).toHaveValue(proSource);
    report.checks.push(
      "explicit Pro source and 5m period survive save and fresh page",
    );
    if (!baseline) {
      assert.equal(
        (
          await page.request.put(root + "/preferences", { data: draft })
        ).status(),
        403,
      );
      const crossScope = root.replace(
        scope,
        "00000000-0000-0000-0000-000000000001",
      );
      assert.equal(
        (
          await page.request.put(crossScope + "/preferences", {
            headers,
            data: draft,
          })
        ).status(),
        404,
      );
      assert.deepEqual(
        await (await page.request.get(root + "/preferences")).json(),
        savedBars,
      );
      report.checks.push(
        "missing CSRF and foreign workspace saves rejected without changing own draft",
      );
      await page.setViewportSize({ width: 390, height: 1000 });
      await open();
      await expect(sourceSelect).toHaveValue(proSource);
      await expect(
        panel.getByLabel("独立采集周期", { exact: true }),
      ).toHaveValue("5m");
      await expect(
        panel.getByLabel("独立采集开始日期", { exact: true }),
      ).toHaveValue(draft.first);
      await expect(
        panel.getByLabel("独立采集结束日期", { exact: true }),
      ).toHaveValue(draft.last);
      await expect(
        panel.getByLabel("独立采集标的", { exact: true }),
      ).toHaveValue(draft.instruments);
      report.checks.push(
        "mobile fresh page preserves explicit minute source/period/dates/instrument",
      );
    }
    report.phase = "switch factor and save visible period";
    await panel
      .getByLabel("采集数据类别", { exact: true })
      .selectOption("factors");
    await expect(panel.getByLabel("独立采集周期", { exact: true })).toHaveValue(
      "1d",
    );
    await panel.getByRole("button", { name: "保存选择", exact: true }).click();
    await expect(panel).toContainText("已为当前用户和工作空间保存选择");
    const saved = await (await page.request.get(root + "/preferences")).json();
    report.saved_factor_period = saved.granularity;
    assert.equal(saved.granularity, baseline ? "5m" : "1d");
    assert.equal(saved.source, "mairui.factor.history");
    assert.equal(saved.first, draft.first);
    assert.equal(saved.last, draft.last);
    assert.equal(saved.instruments, draft.instruments);
    assert.deepEqual(saved.fields, draft.fields);
    report.checks.push(
      baseline
        ? "reproduced factor draft stores 5m although UI displays 1d"
        : "factor draft saves exactly displayed and executed 1d",
    );
    if (!baseline) {
      for (const width of [1440, 390]) {
        report.phase = `refresh and preview ${width}`;
        await page.setViewportSize({ width, height: 1000 });
        await open();
        await expect(
          panel.getByLabel("采集数据类别", { exact: true }),
        ).toHaveValue("factors");
        await expect(sourceSelect).toHaveValue(saved.source);
        await expect(
          panel.getByLabel("独立采集周期", { exact: true }),
        ).toHaveValue("1d");
        await expect(
          panel.getByLabel("独立采集开始日期", { exact: true }),
        ).toHaveValue(draft.first);
        await expect(
          panel.getByLabel("独立采集结束日期", { exact: true }),
        ).toHaveValue(draft.last);
        await expect(
          panel.getByLabel("已选因子").getByRole("button"),
        ).toHaveCount(2);
        await panel
          .getByRole("button", { name: "预览独立采集计划", exact: true })
          .click();
        await expect(
          panel.getByLabel("独立采集计划", { exact: true }),
        ).toBeVisible({ timeout: 90000 });
        const plan = panel.getByLabel("独立采集计划", { exact: true });
        await expect(plan).toContainText("日线");
        await expect(plan).toContainText("2025-08-31T16:00:00Z");
        await expect(plan).toContainText("2025-09-05T16:00:00Z");
        await expect(plan).toContainText("601288.SH");
        await expect(
          plan.getByLabel("计划来源与研究限制", { exact: true }),
        ).toContainText("来源交易日历有缺日及日历外日期");
        await expect(
          panel.getByLabel("独立采集开始日期", { exact: true }),
        ).toHaveValue(draft.first);
        await expect(
          panel.getByLabel("独立采集结束日期", { exact: true }),
        ).toHaveValue(draft.last);
        assert(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        const axe = await new AxeBuilder({ page })
          .include("#independent-collector")
          .analyze();
        assert.equal(axe.violations.length, 0);
        report.checks.push(
          `${width}: saved category/source/1d/dates/two selected factors restored; explicit dates protected; preview; no overflow; axe zero`,
        );
      }
      report.phase = "reject absent scope and partial date";
      await panel.getByLabel("独立采集标的", { exact: true }).fill("");
      await panel
        .getByLabel("独立采集股票池", { exact: true })
        .selectOption("");
      await panel
        .getByRole("button", { name: "预览独立采集计划", exact: true })
        .click();
      await expect(panel.getByRole("alert")).toContainText(
        "请检查标的、日期范围和字段选择",
      );
      await expect(
        panel.getByLabel("独立采集计划", { exact: true }),
      ).toHaveCount(0);
      await panel
        .getByLabel("独立采集标的", { exact: true })
        .fill(draft.instruments);
      await panel.getByLabel("独立采集结束日期", { exact: true }).fill("");
      await panel
        .getByRole("button", { name: "预览独立采集计划", exact: true })
        .click();
      await expect(panel.getByRole("alert")).toContainText(
        "请同时填写开始和结束日期",
      );
      await expect(
        panel.getByLabel("独立采集开始日期", { exact: true }),
      ).toHaveValue(draft.first);
      await expect(
        panel.getByLabel("独立采集结束日期", { exact: true }),
      ).toHaveValue("");
      report.checks.push(
        "missing instrument/pool and partial date rejected without expanding or replacing explicit scope",
      );
      const jobsAfter = (await (await page.request.get(root + "/jobs")).json())
        .map((job) => job.job_id)
        .sort();
      assert.deepEqual(jobsAfter, jobsBefore);
      report.checks.push("previews and rejected input create no download jobs");
    }
  }
  report.passed = true;
  report.phase = "complete";
} catch (error) {
  report.failure = {
    name: error.name,
    message: secrets
      .reduce(
        (message, secret) =>
          secret ? message.replaceAll(secret, "[redacted]") : message,
        String(error.message),
      )
      .slice(0, 1800),
  };
  process.exitCode = 1;
} finally {
  // Only the dedicated test actor/workspace draft is changed; restore exact prior
  // values when present. No delete endpoint exists for an originally absent draft.
  if (!readerMode && previous && session && page) {
    const restored = await page.request.put(root + "/preferences", {
      headers: { "X-CSRF-Token": session.csrf_token },
      data: previous,
    });
    report.restored = restored.status() === 200;
    if (!report.restored) {
      report.passed = false;
      process.exitCode = 1;
    }
  }
  persist();
  await browser.close();
  console.log(
    JSON.stringify({
      passed: report.passed,
      phase: report.phase,
      checks: report.checks,
      failure: report.failure,
    }),
  );
}
