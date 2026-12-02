"use client";

import { useEffect, useId, useRef, useState } from "react";
import { readResearchResponseFailures } from "../../app/workspace/research-collection-actions";
import styles from "./research-response-receipts.module.css";

const reasons = {
  http_status_rejected: "HTTP 状态未通过校验",
  provider_status_rejected: "来源业务状态未通过校验",
  invalid_json: "响应无法解码为有效 JSON",
  payload_rejected: "响应结构未通过校验",
  response_incomplete: "传输中断或超限，响应不完整",
};
const actions = {
  unauthorized: "管理员应核对证书与订阅，修复后重试失败任务。",
  rate_limited: "来源限流，请确认限流与用量状态，恢复后重试失败任务。",
  unavailable: "检查来源或采集存储状态，恢复后重试失败任务。",
  unverified: "来源格式异常，请核对来源结构和映射版本，修复后重试。",
  timeout: "来源响应未在期限内完成，请检查来源与连接状态后重试。",
};
type Failure = {
  failure_id: string;
  reason: keyof typeof reasons;
  error_code: keyof typeof actions;
  checker_version: string;
  failed_at: string;
  receipt: {
    receipt_id: string;
    instrument_id: string;
    mapping_version: string;
  };
};
type Page = { failures: Failure[]; next_id: string | null };

/** Attempt facts remain separate from current job, RAW conversion and release.
 * Pagination and transient-read recovery never trigger source collection. */
export function ResearchResponseFailures({ job }: { job: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  const [page, setPage] = useState<Page | null>(null);
  const [busy, setBusy] = useState(false),
    [failed, setFailed] = useState(false);
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const generation = useRef(0);
  useEffect(
    () => () => {
      generation.current += 1;
    },
    [],
  );
  async function load(next: (string | undefined)[]) {
    const current = ++generation.current;
    setBusy(true);
    try {
      const result = await readResearchResponseFailures(job, next.at(-1));
      if (current !== generation.current) return;
      if (result.error) setFailed(true);
      else {
        setPage(result.value);
        setCursors(next);
        setFailed(false);
      }
    } catch {
      if (current === generation.current) setFailed(true);
    } finally {
      if (current === generation.current) setBusy(false);
    }
  }
  return (
    <div data-response-failures={job}>
      <button
        type="button"
        className="button button-secondary"
        onClick={() => {
          dialog.current?.showModal();
          if (!page && !busy) void load([undefined]);
        }}
      >
        查看响应检查
      </button>
      <dialog ref={dialog} aria-labelledby={title} className={styles.dialog}>
        <div className={styles.header}>
          <h3 id={title}>来源响应检查</h3>
          <button
            type="button"
            className="button button-secondary"
            onClick={() => dialog.current?.close()}
          >
            关闭响应检查
          </button>
        </div>
        <p>
          历史响应阻断不代表当前任务或发布状态。HTTP
          200不代表数据有效；标准记录数量未知。
        </p>
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => void load([undefined])}
        >
          刷新响应检查
        </button>
        {busy && <p>正在读取检查…</p>}
        {failed && (
          <p role="alert">响应检查读取失败，旧记录仅供参考；请重试。</p>
        )}
        {page && (
          <>
            <p role="status">
              响应检查第 {cursors.length} 页 · 本页 {page.failures.length} 条
            </p>
            {!page.failures.length && (
              <p>
                暂无已记录响应阻断；旧任务可能未记录，不能据此认定质量通过。
              </p>
            )}
            {page.failures.map((f) => (
              <details
                key={f.failure_id}
                data-response-check={f.failure_id}
                className={styles.record}
                open={page.failures.length === 1}
              >
                <summary>
                  {f.receipt.instrument_id} · {reasons[f.reason]}
                </summary>
                <p>{actions[f.error_code]}</p>
                <p>
                  检查版本：{f.checker_version} · 转换版本：
                  {f.receipt.mapping_version}
                </p>
                <p>原响应回执：{f.receipt.receipt_id}</p>
                <p>
                  记录时间：
                  {new Date(f.failed_at).toLocaleString("zh-CN", {
                    timeZone: "Asia/Shanghai",
                  })}
                  （北京时间）
                </p>
              </details>
            ))}
            <button
              type="button"
              className="button button-secondary"
              disabled={busy || cursors.length === 1}
              onClick={() => void load(cursors.slice(0, -1))}
            >
              上一页响应检查
            </button>
            <button
              type="button"
              className="button button-secondary"
              disabled={busy || !page.next_id}
              onClick={() =>
                page.next_id && void load([...cursors, page.next_id])
              }
            >
              下一页响应检查
            </button>
          </>
        )}
      </dialog>
    </div>
  );
}
