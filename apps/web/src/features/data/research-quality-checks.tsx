"use client";

import { useEffect, useId, useRef, useState } from "react";
import { readResearchQualityChecks } from "../../app/workspace/research-collection-actions";
import styles from "./research-response-receipts.module.css";

const status = {
  passed: "检查通过",
  warning: "带警告通过",
  blocked: "发布阻断",
};
type Check = {
  quality_id: string;
  artifact_id: string;
  rule_version: string;
  checked_at: string;
  status: keyof typeof status;
  issue_count: number;
  reasons: {
    code: string;
    severity: "block" | "warning";
    reason: string;
    checks: number;
  }[];
};
type Page = { checks: Check[]; next_id: string | null };

/** Historical decisions are read on demand. A blocked artifact is retained,
 * while its data remains unavailable to publication consumers. */
export function ResearchQualityChecks({ job }: { job: string }) {
  const dialog = useRef<HTMLDialogElement>(null),
    title = useId();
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
      const result = await readResearchQualityChecks(job, next.at(-1));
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
    <div data-research-quality={job}>
      <button
        type="button"
        className="button button-secondary"
        onClick={() => {
          dialog.current?.showModal();
          if (!page && !busy) void load([undefined]);
        }}
      >
        查看发布质量
      </button>
      <dialog ref={dialog} aria-labelledby={title} className={styles.dialog}>
        <div className={styles.header}>
          <h3 id={title}>研究数据发布质量</h3>
          <button
            type="button"
            className="button button-secondary"
            onClick={() => dialog.current?.close()}
          >
            关闭发布质量
          </button>
        </div>
        <p>
          原始已保存不等于已发布。这里显示历史检查及规则版本，不改写旧发布，也不代表当前任务已完成。
        </p>
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => void load([undefined])}
        >
          刷新发布质量
        </button>
        {busy && <p>正在读取质量检查…</p>}
        {failed && (
          <p role="alert">发布质量读取失败，旧记录仅供参考；请重试。</p>
        )}
        {page && (
          <>
            <p role="status">
              质量检查第 {cursors.length} 页 · 本页 {page.checks.length} 项
            </p>
            {!page.checks.length && (
              <p>
                暂无发布质量检查，不能据此认定通过；请结合响应、转换与任务状态排查。
              </p>
            )}
            {page.checks.map((c) => (
              <details
                key={c.quality_id}
                data-quality-check={c.quality_id}
                className={styles.record}
                open={page.checks.length === 1}
              >
                <summary>
                  {status[c.status]} · {c.rule_version}
                </summary>
                {c.status === "blocked" && (
                  <p>
                    该产物未通过发布门禁。核对下列原因，修复后通过独立重处理生成新版本；不要覆盖原始证据或旧引用。
                  </p>
                )}
                <p>
                  相关检查项：{c.issue_count}
                  。同一原因合并计数，不等于记录数量。
                </p>
                <ul>
                  {c.reasons.map((r) => (
                    <li key={`${r.code}:${r.severity}:${r.reason}`}>
                      {r.severity === "block" ? "阻断" : "警告"}：{r.reason} ·{" "}
                      {r.checks} 项
                    </li>
                  ))}
                </ul>
                <p>
                  检查时间：
                  {new Date(c.checked_at).toLocaleString("zh-CN", {
                    timeZone: "Asia/Shanghai",
                  })}
                  （北京时间）
                </p>
                <p>质量标识：{c.quality_id}</p>
              </details>
            ))}
            <button
              type="button"
              className="button button-secondary"
              disabled={busy || cursors.length === 1}
              onClick={() => void load(cursors.slice(0, -1))}
            >
              上一页质量检查
            </button>
            <button
              type="button"
              className="button button-secondary"
              disabled={busy || !page.next_id}
              onClick={() =>
                page.next_id && void load([...cursors, page.next_id])
              }
            >
              下一页质量检查
            </button>
          </>
        )}
      </dialog>
    </div>
  );
}
