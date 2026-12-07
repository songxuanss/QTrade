"use client";

import { useState } from "react";
import { submitSweep } from "../../app/workspace/backtest-actions";
import { wallClockToUtcIso } from "./datetime";
import type { BacktestDatasetInfo, WorkspaceStrategy } from "../auth/server";

function localDateTime(value: string) {
  const date = new Date(value);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function SweepPanel({
  datasets,
  strategies,
  canRun,
}: {
  datasets: BacktestDatasetInfo[];
  strategies: WorkspaceStrategy[];
  canRun: boolean;
}) {
  const runnable = strategies.filter((item) => !item.archived);
  const [strategyId, setStrategyId] = useState(runnable[0]?.strategy_id ?? "");
  const strategy =
    runnable.find((item) => item.strategy_id === strategyId) ?? runnable[0];
  const [version, setVersion] = useState(strategy?.current_version ?? 1);
  const [datasetId, setDatasetId] = useState(datasets[0]?.dataset_id ?? "");
  const dataset =
    datasets.find((item) => item.dataset_id === datasetId) ?? datasets[0];
  const [start, setStart] = useState(
    dataset ? localDateTime(dataset.start) : "",
  );
  const [end, setEnd] = useState(dataset ? localDateTime(dataset.end) : "");
  const [initialCash, setInitialCash] = useState("100000");
  const [gridText, setGridText] = useState(
    '{"fast": [3, 5], "slow": [10, 20]}',
  );
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setMessage("");
    let grid: Record<string, unknown[]>;
    try {
      grid = JSON.parse(gridText);
      if (
        !grid ||
        typeof grid !== "object" ||
        Array.isArray(grid) ||
        Object.values(grid).some(
          (values) => !Array.isArray(values) || values.length === 0,
        )
      )
        throw new Error("invalid grid");
    } catch {
      setMessage("参数网格必须是 JSON 对象，且每个参数对应非空候选数组。");
      return;
    }
    setBusy(true);
    const result = await submitSweep({
      strategyId: strategy?.strategy_id ?? "",
      version,
      datasetId: dataset?.dataset_id ?? "",
      start: wallClockToUtcIso(start),
      end: wallClockToUtcIso(end),
      initialCash,
      currency: "CNY",
      costModelVersion: "cost.v1",
      parameters: {},
      executionModel: { timezone_name: "Asia/Shanghai", settlement_days: 1 },
      parameterGrid: grid,
    });
    setBusy(false);
    setMessage(
      result.ok
        ? `已排队 ${result.runs ?? 0} 个回测运行，可在最近任务中查看进度。`
        : (result.error ?? "参数扫描创建失败。"),
    );
  }

  return (
    <details className="panel">
      <summary>参数扫描（网格，最多 50 个运行）</summary>
      <p className="page-description">
        对冻结策略版本展开参数网格，每组参数生成独立回测运行；组合数超过 50
        或任一参数不合法时整体拒绝。
      </p>
      {message && (
        <p role="status" aria-live="polite" className="data-notice">
          {message}
        </p>
      )}
      <div className="collector-form">
        <label>
          策略
          <select
            aria-label="扫描策略"
            value={strategyId}
            onChange={(event) => {
              setStrategyId(event.target.value);
              const next = runnable.find(
                (item) => item.strategy_id === event.target.value,
              );
              setVersion(next?.current_version ?? 1);
            }}
          >
            {runnable.map((item) => (
              <option key={item.strategy_id} value={item.strategy_id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          版本
          <select
            aria-label="扫描版本"
            value={version}
            onChange={(event) => setVersion(Number(event.target.value))}
          >
            {(strategy?.strategy_versions ?? []).map((item) => (
              <option key={item.version} value={item.version}>
                v{item.version}
              </option>
            ))}
          </select>
        </label>
        <label>
          数据集
          <select
            aria-label="扫描数据集"
            value={datasetId}
            onChange={(event) => {
              setDatasetId(event.target.value);
              const next = datasets.find(
                (item) => item.dataset_id === event.target.value,
              );
              if (next) {
                setStart(localDateTime(next.start));
                setEnd(localDateTime(next.end));
              }
            }}
          >
            {datasets.map((item) => (
              <option key={item.dataset_id} value={item.dataset_id}>
                {item.instrument_ids.join(",")} · {item.granularity} · v
                {item.version}
              </option>
            ))}
          </select>
        </label>
        <label>
          开始时间
          <input
            type="datetime-local"
            aria-label="扫描开始时间"
            value={start}
            onChange={(event) => setStart(event.target.value)}
          />
        </label>
        <label>
          结束时间
          <input
            type="datetime-local"
            aria-label="扫描结束时间"
            value={end}
            onChange={(event) => setEnd(event.target.value)}
          />
        </label>
        <label>
          初始资金
          <input
            type="number"
            aria-label="扫描初始资金"
            value={initialCash}
            onChange={(event) => setInitialCash(event.target.value)}
          />
        </label>
      </div>
      <label>
        参数网格 JSON
        <textarea
          aria-label="扫描参数网格"
          rows={4}
          value={gridText}
          onChange={(event) => setGridText(event.target.value)}
          spellCheck={false}
        />
      </label>
      <button
        type="button"
        className="button button-primary"
        disabled={busy || !canRun || !strategy || !dataset}
        onClick={() => void submit()}
      >
        提交参数扫描
      </button>
    </details>
  );
}
