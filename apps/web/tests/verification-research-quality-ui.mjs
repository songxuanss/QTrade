/** Real identity/UI/API/PG/archive; incomplete/repair inputs are explicit fixtures. */
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { chromium, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { openDataView } from "./data-workbench-navigation.mjs";

const read = (p) => JSON.parse(readFileSync(`../../.tools/${p}`));
const admin = read("sso-local/state.json"),
  reader = read("verification-local/approver.json");
const targets = read("verification-local/research-quality-v2-fixtures.json");
const scope = targets[0].scope_id;
const root = `http://127.0.0.1:3122/api/v1/workspaces/${scope}/data/collector/research`;
const origin = "http://127.0.0.1:13000";
const live = process.argv.includes("--live-references")
  ? ["financial", "distribution"].map((kind) => ({
      ...read(
        `verification-local/review/research-quality-v2-${kind}-ui-results.json`,
      ).download,
      kind,
    }))
  : [];
const results = [];
let passed = false,
  phase = "login",
  active;
const save = () =>
  writeFileSync(
    "../../.tools/verification-local/review/research-quality-v2-ui.json",
    JSON.stringify({ passed, phase, results }, null, 2),
    { mode: 0o600 },
  );
const browser = await chromium.launch();
save();
try {
  for (const role of ["admin", "reader"]) {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 1000 },
    });
    const page = await context.newPage();
    active = page;
    page.setDefaultTimeout(30000);
    await page.goto(origin + "/workspace/data", { timeout: 90000 });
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
        phase = `${role} ${width} ${target.case}`;
        await openDataView(page, "财务与事件", "财务报表");
        const endpoint = `${root}/jobs/${target.request_id}/quality-checks`;
        const response = await page.request.get(endpoint);
        assert.equal(response.status(), 200);
        assert.equal(response.headers()["cache-control"], "no-store");
        const first = await response.json();
        assert.equal(first.scope_id, scope);
        assert.equal(first.request_id, target.request_id);
        assert.equal(first.checks.length, Math.min(20, target.checks));
        for (const c of first.checks) {
          assert.equal(c.rule_version, "research-quality.v2");
          assert.equal(
            c.issue_count,
            c.reasons.reduce((n, r) => n + r.checks, 0),
          );
          if (c.status === "blocked")
            assert(
              c.reasons.some(
                (r) =>
                  r.code === "raw_plan_incomplete" && r.severity === "block",
              ),
            );
        }
        const row = page.locator(`[data-research-job="${target.request_id}"]`);
        const job = await (
          await page.request.get(`${root}/jobs/${target.request_id}`)
        ).json();
        const listed = await (await page.request.get(`${root}/jobs`)).json();
        assert.equal(
          listed.find((j) => j.request_id === target.request_id)?.request
            ?.source,
          "verification.research.quality.v2",
        );
        assert.equal(job.publication_id, target.publication_id);
        if (!target.publication_id) {
          assert.equal(job.state, "failed");
          await expect(
            row.getByRole("button", { name: "浏览财务版本", exact: true }),
          ).toBeDisabled();
          assert.equal(
            (
              await page.request.get(
                `${root}/publications/${target.first_artifact_id}`,
              )
            ).status(),
            404,
          );
        }
        const panel = row.locator(
          `[data-research-quality="${target.request_id}"]`,
        );
        await panel
          .getByRole("button", { name: "查看发布质量", exact: true })
          .focus();
        await page.keyboard.press("Enter");
        const dialog = panel.getByRole("dialog", {
          name: "研究数据发布质量",
          exact: true,
        });
        await expect(dialog.getByRole("status")).toContainText(
          `第 1 页 · 本页 ${first.checks.length} 项`,
        );
        await expect(dialog).toContainText("不改写旧发布");
        if (first.next_id) {
          await dialog
            .getByRole("button", { name: "下一页质量检查", exact: true })
            .click();
          await expect(dialog.getByRole("status")).toContainText(
            "第 2 页 · 本页 2 项",
          );
          await dialog
            .getByRole("button", { name: "上一页质量检查", exact: true })
            .click();
          await expect(dialog.locator("[data-quality-check]")).toHaveCount(20);
        }
        // Open a known blocked check with the same keyboard interaction as users.
        const id = first.checks.find((c) => c.status === "blocked").quality_id;
        const detail = dialog.locator(`[data-quality-check="${id}"]`);
        await detail.locator("summary").focus();
        if ((await detail.getAttribute("open")) === null)
          await page.keyboard.press("Enter");
        await expect(detail).toContainText("原始分片缺失或分页链不完整");
        await expect(detail).toContainText("不等于记录数量");
        if (width === 390 && target.case === "blocked") {
          const abort = (route) =>
            route.request().method() === "POST"
              ? route.abort("failed")
              : route.continue();
          await page.route("**/workspace/data**", abort);
          await dialog
            .getByRole("button", { name: "刷新发布质量", exact: true })
            .click();
          await expect(dialog.getByRole("alert")).toContainText(
            "旧记录仅供参考",
          );
          await page.unroute("**/workspace/data**", abort);
          await dialog
            .getByRole("button", { name: "刷新发布质量", exact: true })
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
          path: `../../.tools/verification-local/review/research-quality-${role}-${width}-${target.case}.png`,
        });
        await page.keyboard.press("Escape");
        await expect(dialog).not.toBeVisible();
        await page.reload({ timeout: 90000 });
        assert.deepEqual(
          await (await page.request.get(endpoint)).json(),
          first,
        );
        results.push({
          role,
          width,
          fixture: true,
          case: target.case,
          request_id: target.request_id,
          persisted: true,
          axe: 0,
        });
        save();
      }
    }
    for (const ref of live) {
      phase = `${role} ${ref.kind} live quality`;
      await openDataView(
        page,
        "财务与事件",
        ref.kind === "financial" ? "财务报表" : "分红与送转",
      );
      const response = await page.request.get(
        `${root}/jobs/${ref.request_id}/quality-checks`,
      );
      assert.equal(response.status(), 200);
      const value = await response.json();
      assert(value.checks.length > 0);
      assert(
        value.checks.every(
          (c) =>
            c.rule_version === "research-quality.v2" && c.status === "warning",
        ),
      );
      const panel = page.locator(`[data-research-quality="${ref.request_id}"]`);
      await panel
        .getByRole("button", { name: "查看发布质量", exact: true })
        .click();
      const dialog = panel.getByRole("dialog", {
        name: "研究数据发布质量",
        exact: true,
      });
      await expect(dialog).toContainText("带警告通过 · research-quality.v2");
      await page.keyboard.press("Escape");
      results.push({
        role,
        fixture: false,
        kind: ref.kind,
        current_rule: true,
      });
      save();
    }
    const endpoint = `${root}/jobs/${targets[0].request_id}/quality-checks`;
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
    assert(
      [403, 404].includes(
        (
          await page.request.get(
            endpoint.replace(scope, "00000000-0000-0000-0000-000000000001"),
          )
        ).status(),
      ),
    );
    await context.close();
  }
  const context = await browser.newContext();
  assert.equal(
    (
      await context.request.get(
        `${root}/jobs/${targets[0].request_id}/quality-checks`,
      )
    ).status(),
    401,
  );
  await context.close();
  passed = true;
  save();
  console.log(
    `PASS research quality UI: 8 fixture cases, ${live.length * 2} live reads, paging/roles/refresh/recovery and axe0`,
  );
} catch (error) {
  save();
  console.error(
    `FAIL research quality UI at ${phase}:`,
    error?.name ?? "Error",
  );
  if (
    active &&
    !active.isClosed() &&
    new URL(active.url()).pathname === "/workspace/data"
  )
    await active
      .screenshot({
        path: "../../.tools/verification-local/review/research-quality-diagnostic.png",
        fullPage: true,
      })
      .catch(() => {});
  process.exitCode = 1;
} finally {
  await browser.close();
}
