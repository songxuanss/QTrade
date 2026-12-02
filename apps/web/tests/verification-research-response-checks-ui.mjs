/** Controlled rejections through real deployed identity/API/PG and immutable RAW.
 * Fixtures are terminal executor scenarios, never actual supplier incidents. */
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { chromium, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { openDataView } from "./data-workbench-navigation.mjs";

const read = (p) => JSON.parse(readFileSync(`../../.tools/${p}`));
const admin = read("sso-local/state.json"),
  reader = read("verification-local/approver.json");
const targets = [
  ...read("verification-local/response-checks-research-response-fixtures.json"),
  ...read(
    "verification-local/response-checks-research-response-partial-fixtures.json",
  ),
];
const scope = targets[0].scope_id;
const origin = "http://127.0.0.1:13000";
const root = `http://127.0.0.1:3122/api/v1/workspaces/${scope}/data/collector/research`;
const browser = await chromium.launch();
const checks = [];
const liveReferences = process.argv.includes("--live-references")
  ? ["financial", "distribution"].map((kind) => ({
      ...read(
        `verification-local/review/research-response-checks-${kind}-ui-results.json`,
      ).download,
      kind: kind === "financial" ? "financial_statement" : "corporate_action",
    }))
  : [];
let passed = false;
let phase = "login";
let activePage;
const persist = () =>
  writeFileSync(
    "../../.tools/verification-local/review/research-response-checks-ui.json",
    JSON.stringify(
      {
        passed,
        checks,
        integration: "controlled source; real SSO/UI/API/PG/archive",
      },
      null,
      2,
    ),
    { mode: 0o600 },
  );
try {
  for (const role of ["admin", "reader"]) {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 1000 },
    });
    const page = await context.newPage();
    activePage = page;
    page.setDefaultTimeout(30000);
    await page.goto(`${origin}/workspace/data`, { timeout: 90000 });
    await page
      .getByRole("textbox", { name: "邮箱", exact: true })
      .fill(
        role === "admin" ? "qtrade-integration@example.test" : reader.email,
      );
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
    await page.getByLabel("切换工作区", { exact: true }).selectOption(scope);
    await page.getByRole("button", { name: "切换", exact: true }).click();
    await expect(page).toHaveURL(origin + "/", { timeout: 60000 });
    await page.goto(origin + "/workspace/data", { timeout: 90000 });
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
      for (const target of targets) {
        phase = `${role} ${width} ${target.kind} ${target.receipt.complete ? "complete" : "partial"}`;
        await openDataView(
          page,
          "财务与事件",
          target.kind === "financial_statement" ? "财务报表" : "分红与送转",
        );
        const endpoint = `${root}/jobs/${target.request_id}/response-failures`;
        const response = await page.request.get(endpoint + "?limit=20");
        assert.equal(response.status(), 200);
        assert.equal(response.headers()["cache-control"], "no-store");
        const first = await response.json();
        assert.equal(first.request_id, target.request_id);
        assert.equal(first.scope_id, scope);
        assert.equal(first.failures.length, Math.min(20, target.receipt_count));
        for (const f of first.failures) {
          assert.equal(f.schema_version, 2);
          assert.equal(f.normalized_record_count, null);
          assert.equal(f.receipt.complete, target.receipt.complete);
          assert.equal(f.receipt.http_status, target.receipt.http_status);
          assert.equal(f.receipt.body_bytes, target.receipt.body_bytes);
          assert.equal(f.receipt.body_sha256, target.receipt.body_sha256);
          assert(
            !("body" in f.receipt) &&
              !("url" in f.receipt) &&
              !("headers" in f.receipt),
          );
          assert.equal(
            f.reason,
            !target.receipt.complete
              ? "response_incomplete"
              : target.receipt.http_status === 401
                ? "http_status_rejected"
                : "invalid_json",
          );
        }
        const job = await (
          await page.request.get(`${root}/jobs/${target.request_id}`)
        ).json();
        assert.equal(job.state, "failed");
        assert.equal(job.publication_id, null);
        const old = await (
          await page.request.get(
            `${root}/jobs/${target.request_id}/processing-failures`,
          )
        ).json();
        assert.deepEqual(old, []);
        const panel = page.locator(
          `[data-response-failures="${target.request_id}"]`,
        );
        await panel
          .getByRole("button", { name: "查看响应检查", exact: true })
          .focus();
        await page.keyboard.press("Enter");
        const dialog = panel.getByRole("dialog", {
          name: "来源响应检查",
          exact: true,
        });
        await expect(dialog.getByRole("status")).toContainText(
          `第 1 页 · 本页 ${first.failures.length} 条`,
        );
        await expect(dialog).toContainText("标准记录数量未知");
        await expect(dialog.locator("[data-response-check]")).toHaveCount(
          first.failures.length,
        );
        if (first.next_id) {
          await dialog
            .getByRole("button", { name: "下一页响应检查", exact: true })
            .click();
          await expect(dialog.getByRole("status")).toContainText(
            "第 2 页 · 本页 1 条",
          );
          await dialog
            .getByRole("button", { name: "上一页响应检查", exact: true })
            .click();
          await expect(dialog.locator("[data-response-check]")).toHaveCount(20);
        }
        await dialog.locator("summary").first().focus();
        if (
          (await dialog.locator("details").first().getAttribute("open")) ===
          null
        )
          await page.keyboard.press("Enter");
        await expect(dialog).toContainText("原响应回执");
        if (width === 390 && target === targets[0]) {
          const abort = (route) =>
            route.request().method() === "POST"
              ? route.abort("failed")
              : route.continue();
          await page.route("**/workspace/data**", abort);
          await dialog
            .getByRole("button", { name: "刷新响应检查", exact: true })
            .click();
          await expect(dialog.getByRole("alert")).toContainText(
            "旧记录仅供参考",
          );
          await page.unroute("**/workspace/data**", abort);
          await dialog
            .getByRole("button", { name: "刷新响应检查", exact: true })
            .click();
          await expect(dialog.getByRole("alert")).toHaveCount(0);
        }
        assert.equal(
          (await new AxeBuilder({ page }).include("dialog[open]").analyze())
            .violations.length,
          0,
        );
        assert(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
        await dialog.screenshot({
          path: `../../.tools/verification-local/review/research-response-checks-${role}-${width}-${targets.indexOf(target)}.png`,
        });
        await page.keyboard.press("Escape");
        await expect(dialog).not.toBeVisible();
        await page.reload({ timeout: 90000 });
        const refreshed = await (
          await page.request.get(endpoint + "?limit=20")
        ).json();
        assert.deepEqual(refreshed, first);
        checks.push({
          role,
          width,
          fixture: true,
          kind: target.kind,
          complete: target.receipt.complete,
          records: target.receipt_count,
          refresh: true,
          axe: 0,
        });
        persist();
      }
    }
    for (const reference of liveReferences) {
      assert.equal(reference.scope_id, scope);
      phase = `${role} real ${reference.kind} empty response checks`;
      await openDataView(
        page,
        "财务与事件",
        reference.kind === "financial_statement" ? "财务报表" : "分红与送转",
      );
      const endpoint = `${root}/jobs/${reference.request_id}/response-failures`;
      const response = await page.request.get(endpoint);
      assert.equal(response.status(), 200);
      assert.equal(response.headers()["cache-control"], "no-store");
      assert.deepEqual((await response.json()).failures, []);
      const job = await (
        await page.request.get(`${root}/jobs/${reference.request_id}`)
      ).json();
      assert.equal(job.publication_id, reference.publication_id);
      const panel = page.locator(
        `[data-response-failures="${reference.request_id}"]`,
      );
      await panel
        .getByRole("button", { name: "查看响应检查", exact: true })
        .click();
      const dialog = panel.getByRole("dialog", {
        name: "来源响应检查",
        exact: true,
      });
      await expect(dialog).toContainText("暂无已记录响应阻断");
      await expect(dialog).toContainText("不能据此认定质量通过");
      await page.keyboard.press("Escape");
      checks.push({
        role,
        fixture: false,
        kind: reference.kind,
        current_publication_retained: true,
        checks_empty: true,
      });
      persist();
    }
    const endpoint = `${root}/jobs/${targets[0].request_id}/response-failures`;
    assert.equal(
      (await page.request.get(endpoint + "?limit=101")).status(),
      422,
    );
    assert.equal(
      (
        await page.request.get(
          endpoint + "?after_id=00000000-0000-0000-0000-000000000001",
        )
      ).status(),
      400,
    );
    assert.equal(
      (
        await page.request.get(
          `${root}/jobs/00000000-0000-0000-0000-000000000001/response-failures`,
        )
      ).status(),
      404,
    );
    const cross = await page.request.get(
      endpoint.replace(scope, "00000000-0000-0000-0000-000000000001"),
    );
    assert([403, 404].includes(cross.status()));
    assert.equal((await page.request.get(endpoint + "/body")).status(), 404);
    await context.close();
  }
  const anonymous = await browser.newContext();
  assert.equal(
    (
      await anonymous.request.get(
        `${root}/jobs/${targets[0].request_id}/response-failures`,
      )
    ).status(),
    401,
  );
  await anonymous.close();
  passed = true;
  persist();
  console.log(
    `PASS research response checks: 16 fixture role/viewport cases, ${liveReferences.length * 2} live publication reads, pagination, refresh, read recovery, rejection and axe0`,
  );
} catch (error) {
  console.error(
    `FAIL research response checks at ${phase}:`,
    error?.name ?? "Error",
  );
  if (
    activePage &&
    !activePage.isClosed() &&
    new URL(activePage.url()).pathname === "/workspace/data"
  )
    await activePage
      .screenshot({
        path: "../../.tools/verification-local/review/research-response-checks-diagnostic.png",
        fullPage: true,
      })
      .catch(() => {});
  process.exitCode = 1;
} finally {
  await browser.close();
}
