// @vitest-environment happy-dom

import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { IntradayPanel } from "../../src/features/data/intraday-panel";
import type {
  FinalizationReport,
  IntradaySnapshot,
} from "../../src/features/data/intraday-types";

const actions = vi.hoisted(() => ({
  readIntradayFreshness: vi.fn(),
  readIntradayFinalizations: vi.fn(),
}));
vi.mock("../../src/app/workspace/intraday-actions", () => actions);

const snapshot: IntradaySnapshot = {
  key: {
    scope_id: "00000000-0000-0000-0000-000000000001",
    source: "mairui.history.bars",
    instrument_id: "600519.SH",
    granularity: "5m",
    mapping_version: "mairui.history-bars.v3",
  },
  last_completed_bar: "2026-11-23T02:00:00Z",
  threshold_seconds: 720,
  lag_seconds: 120,
  status: "late",
  checked_at: "2026-11-23T02:20:00Z",
  basis: "probe evidence",
};

const conflictReport: FinalizationReport = {
  scope_id: snapshot.key.scope_id,
  instrument_id: "600519.SH",
  day: "2026-11-23",
  publication: null,
  matched: 11,
  conflicts: [
    { timestamp: "2026-11-23T01:55:00Z", kind: "value_mismatch" },
  ],
  missing: ["2026-11-23T02:05:00Z"],
  limitations: ["盘中观察缺口 1 根，定稿以历史接口为准"],
};

let container: HTMLElement;
let root: Root;

beforeEach(() => {
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.clearAllMocks();
});

async function renderPanel() {
  await act(async () => {
    root.render(<IntradayPanel />);
  });
}

describe("IntradayPanel", () => {
  it("renders nothing for daily-only workspaces", async () => {
    actions.readIntradayFreshness.mockResolvedValue({ snapshots: [] });
    actions.readIntradayFinalizations.mockResolvedValue({ reports: [] });
    await renderPanel();
    expect(container.innerHTML).toBe("");
  });

  it("discloses late freshness, failed finalization and gaps", async () => {
    actions.readIntradayFreshness.mockResolvedValue({ snapshots: [snapshot] });
    actions.readIntradayFinalizations.mockResolvedValue({
      reports: [conflictReport],
    });
    await renderPanel();
    const text = container.textContent ?? "";
    expect(text).toContain("盘中采集监控");
    expect(text).toContain("600519.SH · 5m");
    expect(text).toContain("滞后告警");
    expect(text).toContain("定稿失败：1 处冲突，未发布产物");
    expect(text).toContain("观察缺口 1 根");
    expect(text).toContain("value_mismatch");
    expect(container.querySelector('[role="alert"]')).not.toBeNull();
  });

  it("shows current freshness and successful finalization", async () => {
    actions.readIntradayFreshness.mockResolvedValue({
      snapshots: [{ ...snapshot, status: "current" }],
    });
    actions.readIntradayFinalizations.mockResolvedValue({
      reports: [
        {
          ...conflictReport,
          publication: { publication_id: "p" },
          conflicts: [],
          missing: [],
          limitations: [],
        },
      ],
    });
    await renderPanel();
    const text = container.textContent ?? "";
    expect(text).toContain("当前");
    expect(text).toContain("已定稿，11 根盘中观察一致");
  });

  it("discloses collector unavailability without cached freshness", async () => {
    actions.readIntradayFreshness.mockResolvedValue({ error: "unavailable" });
    actions.readIntradayFinalizations.mockResolvedValue({ reports: [] });
    await renderPanel();
    const alert = container.querySelector('[role="alert"]');
    expect(alert?.textContent).toContain("unavailable");
    expect(alert?.textContent).toContain("不会以缓存冒充最新");
  });
});