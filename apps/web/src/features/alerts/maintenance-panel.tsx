"use client";

import { useEffect, useState } from "react";
import {
  createMaintenanceWindow,
  disableMaintenanceWindow,
  listMaintenanceWindows,
} from "../../app/workspace/maintenance-actions";
import type { MaintenanceWindowItem } from "./maintenance-server";
import { wallClockToUtcIso } from "../backtesting/datetime";

const time = (value: string) =>
  new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: "Asia/Shanghai",
  }).format(new Date(value));

export function MaintenancePanel() {
  const [windows, setWindows] = useState<MaintenanceWindowItem[]>([]);
  const [error, setError] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState({
    name: "",
    reason: "",
    start_at: "",
    end_at: "",
  });

  async function refresh() {
    const result = await listMaintenanceWindows();
    setWindows(result.windows);
    setError(result.error);
  }
  useEffect(() => {
    let cancelled = false;
    listMaintenanceWindows().then((result) => {
      if (cancelled) return;
      setWindows(result.windows);
      setError(result.error);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  async function run(action: () => Promise<string>, ok: string) {
    setBusy(true);
    setMessage("");
    const result = await action();
    setMessage(
      result === "success"
        ? ok
        : result === "denied"
          ? "当前角色没有告警规则管理权限。"
          : result === "invalid"
            ? "请检查名称、理由与起止时间（结束必须晚于开始）。"
            : "操作未完成，请稍后重试。",
    );
    if (result === "success") await refresh();
    setBusy(false);
  }

  return (
    <section className="panel" aria-labelledby="maintenance-title">
      <div className="market-table-top">
        <div>
          <p className="eyebrow">MAINTENANCE</p>
          <h2 id="maintenance-title">维护窗口</h2>
        </div>
        <span>{windows.filter((w) => w.enabled).length} 个启用</span>
      </div>
      <p className="page-description">
        窗口启用期间，规则评估产生的新告警自动静默至窗口结束；创建与停用均写入审计。
      </p>
      {message && (
        <p role="status" aria-live="polite" className="data-notice">
          {message}
        </p>
      )}
      {error ? (
        <p role="alert" className="data-notice">
          维护窗口暂时不可用，请刷新重试。
        </p>
      ) : windows.length === 0 ? (
        <p role="status">
          尚无维护窗口。计划停机或发布前创建窗口可避免告警噪音。
        </p>
      ) : (
        <div
          className="market-table-scroll"
          role="region"
          aria-label="维护窗口列表"
          tabIndex={0}
        >
          <table className="market-table">
            <thead>
              <tr>
                <th>名称</th>
                <th>开始</th>
                <th>结束</th>
                <th>状态</th>
                <th>
                  <span className="sr-only">操作</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {windows.map((window) => (
                <tr key={window.window_id}>
                  <th scope="row">
                    <strong>{window.name}</strong>
                    <small>{window.reason}</small>
                  </th>
                  <td>{time(window.start_at)}</td>
                  <td>{time(window.end_at)}</td>
                  <td>{window.enabled ? "启用" : "已停用"}</td>
                  <td>
                    {window.enabled && (
                      <button
                        type="button"
                        className="market-remove"
                        disabled={busy}
                        onClick={() =>
                          void run(
                            () => disableMaintenanceWindow(window.window_id),
                            "窗口已停用，后续告警恢复正常。",
                          )
                        }
                      >
                        停用
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <details className="market-columns">
        <summary>创建维护窗口</summary>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void run(
              () =>
                createMaintenanceWindow({
                  name: draft.name,
                  reason: draft.reason,
                  start_at: wallClockToUtcIso(draft.start_at),
                  end_at: wallClockToUtcIso(draft.end_at),
                }),
              "维护窗口已创建，期间新告警将静默。",
            );
          }}
        >
          <label>
            名称
            <input
              name="maintenance-name"
              autoComplete="off"
              value={draft.name}
              onChange={(event) =>
                setDraft({ ...draft, name: event.target.value })
              }
              required
              maxLength={120}
            />
          </label>
          <label>
            理由
            <input
              name="maintenance-reason"
              autoComplete="off"
              value={draft.reason}
              onChange={(event) =>
                setDraft({ ...draft, reason: event.target.value })
              }
              required
              maxLength={512}
            />
          </label>
          <label>
            开始时间
            <input
              type="datetime-local"
              name="maintenance-start"
              value={draft.start_at}
              onChange={(event) =>
                setDraft({ ...draft, start_at: event.target.value })
              }
              required
            />
          </label>
          <label>
            结束时间
            <input
              type="datetime-local"
              name="maintenance-end"
              value={draft.end_at}
              onChange={(event) =>
                setDraft({ ...draft, end_at: event.target.value })
              }
              required
            />
          </label>
          <button
            className="button button-primary"
            type="submit"
            disabled={busy}
          >
            创建窗口
          </button>
        </form>
      </details>
    </section>
  );
}
