/** Real deployed SSO/UI/DB reads of explicitly controlled rejected responses.
 * Does not claim UI creation, actual vendor failures or a real retry loop. */
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { chromium, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
const read = (p) => JSON.parse(readFileSync(`../../.tools/${p}`));
const admin = read("sso-local/state.json"),
  reader = read("verification-local/approver.json");
const scope = read("verification-local/budget-scope.json").scope_id;
const fixtures = [401, 200].map((status) =>
  read(`verification-local/response-failure-${status}-fixture.json`),
);
const legacy = read("verification-local/processing-failure-fixture.json");
const real = read(
  "verification-local/review/runtime-cold-resume-download.json",
);
const origin = "http://127.0.0.1:13000";
const endpoint = `http://127.0.0.1:3122/api/v1/workspaces/${scope}/data/collector`;
const browser = await chromium.launch();
const checks = [];
let phase = "login";
async function login(page, role) {
  await page.goto(origin + "/workspace/data", { timeout: 90000 });
  await page
    .getByRole("textbox", { name: "邮箱", exact: true })
    .fill(role === "admin" ? "qtrade-integration@example.test" : reader.email);
  await page
    .getByLabel("密码", { exact: true })
    .fill(role === "admin" ? admin.password : reader.password);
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
  if (!(await page.getByLabel("切换工作区", { exact: true }).isVisible()))
    await page.getByRole("button", { name: "打开主导航", exact: true }).click();
  await page.getByLabel("切换工作区", { exact: true }).selectOption(scope);
  await page.getByRole("button", { name: "切换", exact: true }).click();
  await expect(page).toHaveURL(origin + "/", { timeout: 60000 });
  await page.goto(origin + "/workspace/data", { timeout: 90000 });
}
try {
  for (const role of ["admin", "reader"]) {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 1000 },
    });
    const page = await context.newPage();
    page.setDefaultTimeout(30000);
    let errors = 0;
    page.on("pageerror", () => errors++);
    await login(page, role);
    for (const width of [1440, 390]) {
      await page.setViewportSize({
        width,
        height: width === 1440 ? 1000 : 844,
      });
      for (const item of fixtures) {
        phase = `${role} ${width} response ${item.http_status}`;
        const path = `${endpoint}/jobs/${item.job_id}/parts/${item.part_id}`;
        const response = await page.request.get(path + "/response-failures");
        assert.equal(response.status(), 200);
        assert.equal(response.headers()["cache-control"], "no-store");
        const failures = await response.json();
        assert.equal(failures.length, 1);
        const value = failures[0];
        assert.equal(value.schema_version, 2);
        assert.equal(value.failure_id, item.failure_id);
        assert.equal(value.reason, item.reason);
        assert.equal(value.normalized_record_count, null);
        assert.equal(value.attempt, item.attempt);
        assert(
          !JSON.stringify(value).includes("body_base64") &&
            !JSON.stringify(value).includes("lease_token"),
        );
        assert.deepEqual(
          await (await page.request.get(path + "/processing-failures")).json(),
          [],
        );
        const job = await (
          await page.request.get(`${endpoint}/jobs/${item.job_id}`)
        ).json();
        assert.equal(job.state, "failed");
        assert(job.parts.every((part) => part.publication === null));
        await page.goto(
          `${origin}/workspace/data?data_view=collect&collector_job=${item.job_id}`,
          { timeout: 90000 },
        );
        const run = page.locator(`[data-collector-job="${item.job_id}"]`);
        await expect(run).toBeVisible({ timeout: 90000 });
        const button = run.getByRole("button", {
          name: "查看质量报告",
          exact: true,
        });
        await button.focus();
        await page.keyboard.press("Enter");
        const evidence = run.getByLabel("历史响应与转换阻断记录", {
          exact: true,
        });
        await expect(evidence).toContainText("标准记录数量未知");
        await expect(evidence).toContainText(
          item.http_status === 401
            ? "HTTP 状态未通过校验"
            : "响应无法解码为有效 JSON",
        );
        await expect(evidence).toContainText("任务可能仍在重试");
        await expect(evidence).toContainText("HTTP 200 不代表采集成功");
        await expect(evidence).toContainText(
          item.http_status === 401 ? "来源授权未通过" : "是否已安排重试",
        );
        await expect(evidence).toContainText(
          "collection-response-validation.v1",
        );
        await page.reload({ timeout: 90000 });
        await expect(run).toBeVisible({ timeout: 90000 });
        await button.click();
        await expect(evidence).toContainText("标准记录数量未知");
        assert.deepEqual(
          await (await page.request.get(path + "/response-failures")).json(),
          failures,
        );
        const axe = await new AxeBuilder({ page })
          .include("#independent-collector")
          .analyze();
        assert.equal(axe.violations.length, 0);
        assert(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        await evidence.scrollIntoViewIfNeeded();
        await page.screenshot({
          path: `../../.tools/verification-local/review/response-failure-${role}-${width}-${item.http_status}.png`,
          fullPage: true,
        });
        assert.equal(
          (await page.request.get(path + "/response-failures/body")).status(),
          404,
        );
        const wrongJob = await page.request.get(
          `${endpoint}/jobs/${real.job_id}/parts/${item.part_id}/response-failures`,
        );
        assert.equal(wrongJob.status(), 404);
        const anon = await browser.newContext();
        assert.equal(
          (await anon.request.get(path + "/response-failures")).status(),
          401,
        );
        await anon.close();
        // Cross-scope denial uses a nonmember scope; no request body may choose an actor.
        assert(
          [403, 404].includes(
            (
              await page.request.get(
                `http://127.0.0.1:3122/api/v1/workspaces/00000000-0000-0000-0000-000000000001/data/collector/jobs/${item.job_id}/parts/${item.part_id}/response-failures`,
              )
            ).status(),
          ),
        );
        checks.push({
          role,
          width,
          fixture: true,
          http_status: item.http_status,
          unknown_count: true,
          no_publication: true,
          refresh: true,
          axe: 0,
        });
      }
    }
    phase = role + " legacy normalization compatibility";
    await page.goto(
      `${origin}/workspace/data?data_view=collect&collector_job=${legacy.job_id}`,
      { timeout: 90000 },
    );
    const oldRun = page.locator(`[data-collector-job="${legacy.job_id}"]`);
    await expect(oldRun).toBeVisible({ timeout: 90000 });
    await oldRun
      .getByRole("button", { name: "查看质量报告", exact: true })
      .click();
    await expect(
      oldRun.getByLabel("历史转换阻断记录", { exact: true }),
    ).toContainText("collection-normalization-check.v1");
    phase = role + " real publication quality";
    await page.goto(
      `${origin}/workspace/data?data_view=collect&collector_job=${real.job_id}`,
      { timeout: 90000 },
    );
    const realRun = page.locator(`[data-collector-job="${real.job_id}"]`);
    await expect(realRun).toBeVisible({ timeout: 90000 });
    await realRun
      .getByRole("button", { name: "查看质量报告", exact: true })
      .click();
    await expect(
      realRun.getByLabel("采集质量报告", { exact: true }),
    ).toContainText("检查通过");
    assert.equal(errors, 0);
    checks.push({
      role,
      legacy_v1_preserved: true,
      real_quality_visible: true,
    });
    await context.close();
  }
  writeFileSync(
    "../../.tools/verification-local/review/response-failure-ui.json",
    JSON.stringify(
      {
        passed: true,
        integration:
          "controlled HTTP fixtures; real SSO/UI/API/PG/archive; existing real supplier publication separately verified",
        checks,
      },
      null,
      2,
    ),
    { mode: 0o600 },
  );
  console.log(JSON.stringify({ passed: true, checks }));
} catch (error) {
  console.error(
    JSON.stringify({ passed: false, phase, error_type: error.name }),
  );
  process.exitCode = 1;
} finally {
  await browser.close();
}
