"use client";

import { useEffect, useState } from "react";
import {
  readIntradayFinalizations,
  readIntradayFreshness,
} from "../../app/workspace/intraday-actions";
import type { FinalizationReport, IntradaySnapshot } from "./intraday-types";

const statusLabels: Record<IntradaySnapshot["status"], string> = {
  current: "当前",
  late: "滞后告警",
  closed: "已收盘",
  unknown: "无观察",
};

function barTime(value: string | null): string {
  if (!value) return "无观察";
  // Explicit components: a bare Intl.DateTimeFormat("zh-CN") drops the time,
  // which is the essential part of an intraday bar label.
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(new Date(value));
}

/** Intraday monitoring renders nothing until real observations exist, so the
 * default workbench layout stays unchanged for daily-only workspaces. */
export function IntradayPanel() {
  const [snapshots, setSnapshots] = useState<IntradaySnapshot[]>([]);
  const [reports, setReports] = useState<FinalizationReport[]>([]);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);

  async function refresh() {
    const fresh = await readIntradayFreshness();
    const final = await readIntradayFinalizations();
    setSnapshots(fresh.snapshots ?? []);
    setReports(final.reports ?? []);
    setError(fresh.error ?? final.error ?? "");
    setLoaded(true);
  }

  useEffect(() => {
    let active = true;
    void readIntradayFreshness().then((fresh) =>
      readIntradayFinalizations().then((final) => {
        if (!active) return;
        setSnapshots(fresh.snapshots ?? []);
        setReports(final.reports ?? []);
        setError(fresh.error ?? final.error ?? "");
        setLoaded(true);
      }),
    );
    return () => {
      active = false;
    };
  }, []);

  if (!loaded || (snapshots.length === 0 && reports.length === 0 && !error)) {
    return null;
  }

  return (
    <section className="panel schedule-panel" aria-label="盘中采集监控">
      <h2 className="data-section-heading">盘中采集监控</h2>
      {error && (
        <p role="alert">
          独立采集服务暂不可用（{error}
          ），盘中状态未能更新；不会以缓存冒充最新，请稍后刷新。
        </p>
      )}
      {snapshots.length > 0 && (
        <ul className="schedule-list" aria-label="盘中新鲜度">
          {snapshots.map((snapshot) => (
            <li
              key={`${snapshot.key.instrument_id}-${snapshot.key.granularity}`}
              className="schedule-card"
            >
              <h3>
                {snapshot.key.instrument_id} · {snapshot.key.granularity}
              </h3>
              <p>
                状态：{statusLabels[snapshot.status]}；最后已收盘 bar：
                {barTime(snapshot.last_completed_bar)}；阈值{" "}
                {snapshot.threshold_seconds}s（含滞后 {snapshot.lag_seconds}
                s）。
              </p>
            </li>
          ))}
        </ul>
      )}
      {reports.length > 0 && (
        <ul className="schedule-list" aria-label="定稿对账">
          {reports.map((report) => (
            <li
              key={`${report.instrument_id}-${report.day}`}
              className="schedule-card"
            >
              <h3>
                {report.instrument_id} · {report.day} 定稿
              </h3>
              <p>
                {report.publication
                  ? `已定稿，${report.matched} 根盘中观察一致`
                  : `定稿失败：${report.conflicts.length} 处冲突，未发布产物`}
                {report.missing.length > 0 &&
                  `；观察缺口 ${report.missing.length} 根，定稿以历史接口为准`}
              </p>
              {report.limitations.map((limitation) => (
                <p key={limitation}>{limitation}</p>
              ))}
              {report.conflicts.length > 0 && (
                <p role="alert">
                  冲突明细：
                  {report.conflicts
                    .map(
                      (conflict) => `${conflict.timestamp}（${conflict.kind}）`,
                    )
                    .join("；")}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      <button type="button" onClick={() => void refresh()}>
        刷新盘中状态
      </button>
    </section>
  );
}
