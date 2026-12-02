/** Actual download regression for the prepared conversion seam, not replay UI. */
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { chromium, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
const read = (p) => JSON.parse(readFileSync(`../../.tools/${p}`));
const namespace = process.env.QTRADE_INPUT_REPORT ?? "normalization-input-ui";
assert(/^[a-z0-9-]+$/.test(namespace));
const readOnly = process.argv.includes("--read-only");
const resume = process.argv.includes("--resume");
const readerMode = process.argv.includes("--reader");
const annualFactors = process.env.QTRADE_VERIFY_FACTOR_DEFAULT_YEAR === "true";
assert(!readerMode || readOnly);
const admin = read("sso-local/state.json");
const reader = read("verification-local/approver.json");
const scope = read("verification-local/budget-scope.json").scope_id;
const origin = "http://127.0.0.1:13000";
const root = `http://127.0.0.1:3122/api/v1/workspaces/${scope}/data/collector`;
const report =
  readOnly || resume
    ? {
        ...read(`verification-local/review/${namespace}.json`),
        read_only: true,
        role: readerMode ? "reader" : "admin",
      }
    : {
        scope_id: scope,
        runs: [],
        integration:
          "real SSO/UI/API/Postgres/Worker/MaiRui/RAW/quality/publication/consumer",
      };
const file = `../../.tools/verification-local/review/${namespace}${readOnly ? (readerMode ? "-reader" : "-read-only") : ""}.json`;
const persist = () =>
  writeFileSync(file, JSON.stringify(report, null, 2), { mode: 0o600 });
const browser = await chromium.launch();
let phase = "login",
  page;
try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
  });
  page = await context.newPage();
  page.setDefaultTimeout(30000);
  let browserErrors = 0;
  page.on("pageerror", () => browserErrors++);
  await page.goto(origin + "/workspace/data", { timeout: 90000 });
  await page
    .getByRole("textbox", { name: "邮箱", exact: true })
    .fill(readerMode ? reader.email : "qtrade-integration@example.test");
  await page
    .getByLabel("密码", { exact: true })
    .fill(readerMode ? reader.password : admin.password);
  await page.getByRole("button", { name: "登 录", exact: true }).click();
  await page.waitForURL(
    (u) => ["/workspace/data", "/auth/consent"].includes(u.pathname),
    { timeout: 90000 },
  );
  if (new URL(page.url()).pathname === "/auth/consent")
    await page.getByRole("button", { name: "同意授权", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "数据管理", exact: true }),
  ).toBeVisible({ timeout: 90000 });
  await page.getByLabel("切换工作区", { exact: true }).selectOption(scope);
  await page.getByRole("button", { name: "切换", exact: true }).click();
  await expect(page).toHaveURL(origin + "/", { timeout: 60000 });
  if (readerMode) {
    phase = "reader UI restriction";
    await page.goto(origin + "/workspace/data", { timeout: 90000 });
    await expect(
      page
        .locator("#independent-collector")
        .getByRole("button", { name: "预览独立采集计划", exact: true }),
    ).toHaveCount(0);
    await expect(page.locator("#independent-collector")).toContainText(
      "当前为只读访问",
    );
    phase = "reader API restriction";
    const state = await (
      await page.request.get("http://127.0.0.1:3122/auth/session")
    ).json();
    const denied = await page.request.post(`${root}/preview`, {
      headers: { "X-CSRF-Token": state.csrf_token },
      data: {
        source: "mairui.history.bars",
        dataset_kind: "bars",
        instrument_ids: ["601288.SH"],
        granularity: "1d",
        start: "2025-09-01T00:00:00Z",
        end: "2025-09-02T00:00:00Z",
        mode: "all",
      },
    });
    assert.equal(denied.status(), 403);
  }
  for (const kind of annualFactors ? ["factors"] : ["bars", "factors"]) {
    phase = kind + " selection";
    let run =
      readOnly || resume ? report.runs.find((r) => r.kind === kind) : null;
    if (readOnly) assert(run?.job_id);
    await page.goto(
      origin +
        "/workspace/data" +
        (run?.job_id ? `?collector_job=${run.job_id}` : ""),
      { timeout: 90000 },
    );
    const panel = page.locator("#independent-collector");
    if (!run) {
      await panel
        .getByRole("button", { name: "新建采集", exact: true })
        .click();
      await panel
        .getByLabel("采集数据类别", { exact: true })
        .selectOption(kind);
      await panel
        .getByLabel("采集数据来源", { exact: true })
        .selectOption(
          kind === "bars" ? "mairui.history.bars" : "mairui.factor.history",
        );
      await panel
        .getByLabel("独立采集周期", { exact: true })
        .selectOption("1d");
      await panel.getByLabel("独立采集标的", { exact: true }).fill("601288.SH");
      await panel
        .getByLabel("独立采集开始日期", { exact: true })
        .fill(
          annualFactors ? "" : kind === "bars" ? "2025-01-01" : "2025-09-01",
        );
      await panel
        .getByLabel("独立采集结束日期", { exact: true })
        .fill(
          annualFactors ? "" : kind === "bars" ? "2025-12-31" : "2025-09-05",
        );
      await panel
        .getByLabel("独立采集下载方式", { exact: true })
        .selectOption("all");
      if (kind === "factors") {
        while (await panel.getByRole("button", { name: /^移除因子 / }).count())
          await panel
            .getByRole("button", { name: /^移除因子 / })
            .first()
            .click();
        for (const factor of ["pe_ttm", "roe_ttm"]) {
          const card = panel.locator(`[data-factor-id="${factor}"]`);
          await card.getByRole("checkbox").check();
        }
        await expect(
          panel.getByLabel("已选因子").getByRole("button"),
        ).toHaveCount(2);
      }
      let defaultRange;
      if (annualFactors) {
        const response = await page.request.get(
          `${root}/default-range?source=mairui.factor.history&granularity=1d`,
        );
        assert.equal(response.status(), 200);
        defaultRange = await response.json();
        assert.equal(defaultRange.availability, "estimated_not_verified");
        assert.match(defaultRange.basis, /operator estimate/);
        // Exercise both the explicit shortcut and the blank-date preview. A
        // stale remembered minute period must not influence factor defaults.
        await panel
          .getByRole("button", { name: "使用最近自然年日期", exact: true })
          .click();
        await expect(
          panel.getByLabel("独立采集开始日期", { exact: true }),
        ).toHaveValue(defaultRange.first);
        await expect(
          panel.getByLabel("独立采集结束日期", { exact: true }),
        ).toHaveValue(defaultRange.last);
        await panel.getByLabel("独立采集开始日期", { exact: true }).fill("");
        await panel.getByLabel("独立采集结束日期", { exact: true }).fill("");
      }
      const current = panel.locator("[data-collector-job]");
      const previous = (await current.count())
        ? await current.getAttribute("data-collector-job")
        : null;
      await panel
        .getByRole("button", { name: "预览独立采集计划", exact: true })
        .click();
      await expect(
        panel.getByLabel("独立采集计划", { exact: true }),
      ).toBeVisible({ timeout: 90000 });
      if (annualFactors) {
        await expect(
          panel.getByLabel("独立采集开始日期", { exact: true }),
        ).toHaveValue(defaultRange.first);
        await expect(
          panel.getByLabel("独立采集结束日期", { exact: true }),
        ).toHaveValue(defaultRange.last);
      }
      const ack = panel.getByRole("checkbox", {
        name: "确认计划调用规模",
        exact: true,
      });
      if (await ack.count()) await ack.check();
      await panel
        .getByRole("button", { name: "提交独立采集任务", exact: true })
        .click();
      await expect
        .poll(
          () =>
            panel
              .locator("[data-collector-job]")
              .getAttribute("data-collector-job"),
          { timeout: 90000 },
        )
        .not.toBe(previous);
      const id = await panel
        .locator("[data-collector-job]")
        .getAttribute("data-collector-job");
      run = {
        job_id: id,
        kind,
        expected_records: annualFactors ? null : kind === "bars" ? 243 : 10,
        ...(annualFactors ? { default_range: defaultRange } : {}),
      };
      report.runs.push(run);
      persist();
    }
    const id = run.job_id;
    phase = kind + " worker and publication";
    let job;
    await expect
      .poll(
        async () => {
          const response = await page.request.get(`${root}/jobs/${id}`);
          assert.equal(response.status(), 200);
          job = await response.json();
          return job.state;
        },
        { timeout: 180000, intervals: [1000, 2000] },
      )
      .toBe("completed");
    if (kind === "bars")
      await expect
        .poll(
          async () => {
            job = await (await page.request.get(`${root}/jobs/${id}`)).json();
            return job.parts.every((p) => p.consumer?.state === "visible");
          },
          { timeout: 90000 },
        )
        .toBe(true);
    if (!annualFactors) assert.equal(job.parts.length, kind === "bars" ? 1 : 2);
    assert.deepEqual(
      job.request.fields,
      kind === "bars" ? [] : ["pe_ttm", "roe_ttm"],
    );
    const total = job.parts.reduce(
      (sum, p) => sum + p.publication.record_count,
      0,
    );
    if (annualFactors && run.expected_records === null)
      run.expected_records = total;
    assert.equal(total, run.expected_records);
    if (annualFactors) {
      assert.equal(
        Date.parse(job.request.start),
        Date.parse(run.default_range.start),
      );
      assert.equal(
        Date.parse(job.request.end),
        Date.parse(run.default_range.end),
      );
      const dates = { pe_ttm: [], roe_ttm: [] };
      for (const field of Object.keys(dates)) {
        const parts = job.parts
          .filter((part) => part.field === field)
          .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
        assert(parts.length > 0);
        assert.equal(Date.parse(parts[0].start), Date.parse(job.request.start));
        assert.equal(Date.parse(parts.at(-1).end), Date.parse(job.request.end));
        for (let i = 1; i < parts.length; i++)
          assert.equal(
            Date.parse(parts[i - 1].end),
            Date.parse(parts[i].start),
          );
      }
      for (const part of job.parts) {
        const records = [];
        let offset = 0;
        do {
          const response = await page.request.get(
            `${root}/publications/${part.publication.publication_id}/records?offset=${offset}`,
          );
          assert.equal(response.status(), 200);
          const data = await response.json();
          records.push(...data.records);
          offset = data.next_offset;
        } while (offset !== null);
        assert.equal(records.length, part.publication.record_count);
        assert.equal(
          new Set(records.map((r) => r.trade_date)).size,
          records.length,
        );
        assert(
          records.every(
            (r) =>
              r.factor_id === part.field &&
              r.trade_date >= run.default_range.first &&
              r.trade_date <= run.default_range.last,
          ),
        );
        dates[part.field].push(...records.map((r) => r.trade_date));
      }
      for (const fieldDates of Object.values(dates)) {
        assert.equal(new Set(fieldDates).size, fieldDates.length);
        assert.equal(fieldDates.sort().at(-1), run.default_range.last);
      }
      run.observation_counts = Object.fromEntries(
        Object.entries(dates).map(([field, days]) => [field, days.length]),
      );
    }
    assert(job.parts.every((p) => p.publication.raw_record_count > 0));
    run.parts = job.parts.map((p) => ({
      part_id: p.part_id,
      publication_id: p.publication.publication_id,
      records: p.publication.record_count,
      field: p.field,
    }));
    run.state = job.state;
    persist();
    phase = kind + " browse and refresh";
    for (const viewport of [
      { width: 1440, height: 1000 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      await page.reload({ timeout: 90000 });
      await expect(panel.locator("[data-collector-job]")).toHaveAttribute(
        "data-collector-job",
        id,
        { timeout: 90000 },
      );
      for (const part of job.parts) {
        const row = panel.locator(`[data-collector-part="${part.part_id}"]`);
        await row
          .getByRole("button", {
            name: kind === "bars" ? "查看行情记录" : "查看因子数据",
            exact: true,
          })
          .focus();
        await page.keyboard.press("Enter");
        const preview = panel.getByLabel("采集数据预览", { exact: true });
        await expect(preview.locator("tbody tr")).toHaveCount(
          Math.min(100, part.publication.record_count),
          { timeout: 30000 },
        );
        if (kind === "factors") await expect(preview).toContainText(part.field);
      }
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      assert.equal(
        (
          await new AxeBuilder({ page })
            .include("#independent-collector")
            .analyze()
        ).violations.length,
        0,
      );
    }
    run.refresh_verified = true;
    run.desktop_mobile_axe = 0;
    run.keyboard_browse = true;
    persist();
    if (kind === "bars") {
      phase = "frozen chart keyboard navigation";
      const link = panel
        .getByRole("link", { name: "终端可见 · 查看图表", exact: true })
        .first();
      await link.focus();
      await page.keyboard.press("Enter");
      phase = "frozen chart heading";
      // Supplier abbreviations can include current status prefixes (for
      // example XD). Verify this publication's actual name and identity, never
      // a hard-coded display string that can change without changing the stock.
      const expectedName = job.parts[0].publication.instrument_name;
      await expect(page.locator("#market-chart-heading")).toContainText(
        job.request.instrument_ids[0],
        { timeout: 30000 },
      );
      await expect(page.locator("#market-chart-heading")).toContainText(
        expectedName,
      );
      run.instrument_name = expectedName;
      assert.equal(
        new URL(page.url()).searchParams.get("dataset_id"),
        job.parts[0].consumer.dataset_id,
      );
      phase = "frozen chart refresh";
      await page.reload({ timeout: 90000 });
      await expect(page.locator(".market-chart svg")).toBeVisible();
      phase = "frozen chart API";
      const chart = await page.request.get(
        `http://127.0.0.1:3122/api/v1/workspaces/${scope}/market-watch/chart?instrument_id=601288.SH&granularity=1d&days=30&dataset_id=${job.parts[0].consumer.dataset_id}`,
      );
      assert.equal(chart.status(), 200);
      phase = "frozen chart window and source binding";
      const bars = (await chart.json()).bars;
      const source = [];
      let offset = 0;
      while (true) {
        const response = await page.request.get(
          `${root}/publications/${job.parts[0].publication.publication_id}/records?offset=${offset}`,
        );
        assert.equal(response.status(), 200);
        const data = await response.json();
        source.push(...data.records);
        if (data.next_offset === null) break;
        offset = data.next_offset;
      }
      assert.equal(source.length, 243);
      const until =
        Math.max(...source.map((r) => Date.parse(r.timestamp))) + 86400000;
      const expected = source.filter(
        (r) => Date.parse(r.timestamp) >= until - 30 * 86400000,
      );
      assert.equal(bars.length, expected.length);
      assert.deepEqual(
        bars.map((r) => r.timestamp),
        expected.map((r) => r.timestamp),
      );
      assert(
        bars.every((r) => r.dataset_id === job.parts[0].consumer.dataset_id),
      );
      assert(
        bars.every((r, i) => Number(r.close) === Number(expected[i].close)),
      );
      run.chart_window_records = bars.length;
      run.frozen_chart = true;
      persist();
      await page.setViewportSize({ width: 1440, height: 1000 });
    }
  }
  assert.equal(browserErrors, 0);
  if (report.failed_phase) {
    report.previous_failure = report.failed_phase;
    delete report.failed_phase;
  }
  report.completed_at = new Date().toISOString();
  persist();
  console.log(
    annualFactors
      ? "PASS default-year selected factors: real Worker/RAW/quality/publication, complete public pagination, browse/refresh and desktop/mobile axe0"
      : "PASS prepared downloads: 243 daily bars and two selected factors/10 values, real Worker/RAW/quality/publication, frozen chart, browse/refresh and desktop/mobile axe0",
  );
} catch (error) {
  report.failed_phase = phase;
  persist();
  console.error(
    `FAIL prepared download UI at ${phase}: ${error?.name ?? "Error"}`,
  );
  if (
    page &&
    !page.isClosed() &&
    ["/workspace/data", "/workspace/market"].includes(
      new URL(page.url()).pathname,
    )
  )
    await page
      .screenshot({
        path: `../../.tools/verification-local/review/${namespace}-diagnostic.png`,
      })
      .catch(() => {});
  process.exitCode = 1;
} finally {
  await browser.close();
}
