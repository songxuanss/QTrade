"use client";

import { useCallback, useEffect, useState } from "react";
import {
  createSecret,
  listSecrets,
  rotateSecret,
  testSecret,
} from "../../app/workspace/secret-actions";
import type { SecretItem } from "./secrets-server";

const KIND_LABELS: Record<string, string> = {
  collector_token: "采集服务令牌",
  mairui_licence: "MaiRui 证书",
  smtp_password: "SMTP 密码",
  webhook_secret: "Webhook 密钥",
  generic: "通用密钥",
};
const TEST_LABELS: Record<string, string> = {
  passed: "通过",
  failed: "失败",
  unavailable: "不支持在线测试",
};

export function SecretsPanel() {
  const [secrets, setSecrets] = useState<SecretItem[]>([]);
  const [error, setError] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [rotatingId, setRotatingId] = useState<string | null>(null);
  const [rotateValue, setRotateValue] = useState("");
  const [draft, setDraft] = useState({
    name: "",
    kind: "collector_token",
    value: "",
  });

  const refresh = useCallback(async () => {
    const result = await listSecrets();
    setSecrets(result.secrets);
    setError(result.error);
  }, []);
  useEffect(() => {
    let cancelled = false;
    listSecrets().then((result) => {
      if (cancelled) return;
      setSecrets(result.secrets);
      setError(result.error);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  async function run(
    action: () => Promise<{ status: string; secret?: SecretItem }>,
    ok: string,
  ) {
    setBusy(true);
    setMessage("");
    const result = await action();
    if (result.status === "success") {
      setMessage(ok);
      await refresh();
    } else {
      setMessage(
        result.status === "denied"
          ? "当前角色没有密钥管理权限。"
          : result.status === "invalid"
            ? "输入不符合要求：名称 1-64 字符，密钥值 8-4096 字符。"
            : "操作未完成，请稍后重试或检查服务健康。",
      );
    }
    setBusy(false);
  }

  return (
    <section className="panel" aria-labelledby="secrets-title">
      <div className="market-table-top">
        <div>
          <p className="eyebrow">CREDENTIAL VAULT</p>
          <h2 id="secrets-title">密钥管理</h2>
        </div>
        <span>{secrets.length} 项</span>
      </div>
      <p className="page-description">
        密钥以 AES-256-GCM
        加密存储，列表只展示掩码提示，值永不可读回；轮换递增版本并写入审计。
        采集服务令牌支持在线连接测试，其他类型明确标注不支持。
      </p>
      {message && (
        <p role="status" aria-live="polite" className="data-notice">
          {message}
        </p>
      )}
      {error ? (
        <p role="alert" className="data-notice">
          密钥列表暂时不可用，请刷新或检查服务健康。
        </p>
      ) : secrets.length === 0 ? (
        <p role="status">
          尚无密钥。先添加采集服务令牌等凭证，之后可在此轮换并审计。
        </p>
      ) : (
        <div
          className="market-table-scroll"
          role="region"
          aria-label="密钥列表"
          tabIndex={0}
        >
          <table className="market-table">
            <thead>
              <tr>
                <th>名称</th>
                <th>类型</th>
                <th>版本</th>
                <th>掩码</th>
                <th>最近测试</th>
                <th>
                  <span className="sr-only">操作</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {secrets.map((item) => (
                <tr key={item.secret_id}>
                  <th scope="row">
                    <strong>{item.name}</strong>
                    <small>
                      {new Date(item.updated_at).toLocaleString("zh-CN", {
                        timeZone: "Asia/Shanghai",
                      })}
                    </small>
                  </th>
                  <td>{KIND_LABELS[item.kind] ?? item.kind}</td>
                  <td className="market-number">v{item.version}</td>
                  <td className="market-number">{item.hint}</td>
                  <td>
                    {item.last_test_status
                      ? `${TEST_LABELS[item.last_test_status]} · ${item.last_test_detail ?? ""}`
                      : "未测试"}
                  </td>
                  <td>
                    <button
                      type="button"
                      className="market-chart-open"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          const result = await testSecret(item.secret_id);
                          return result;
                        }, "测试已完成，结果见列表。")
                      }
                    >
                      测试连接
                    </button>
                    <button
                      type="button"
                      className="market-remove"
                      disabled={busy}
                      onClick={() => {
                        setRotatingId(
                          rotatingId === item.secret_id ? null : item.secret_id,
                        );
                        setRotateValue("");
                      }}
                    >
                      轮换
                    </button>
                    {rotatingId === item.secret_id && (
                      <span>
                        <input
                          type="password"
                          aria-label={`轮换 ${item.name} 的新密钥值`}
                          autoComplete="new-password"
                          value={rotateValue}
                          onChange={(event) =>
                            setRotateValue(event.target.value)
                          }
                        />
                        <button
                          type="button"
                          className="market-chart-open"
                          disabled={busy || rotateValue.length < 8}
                          onClick={() =>
                            void run(async () => {
                              const result = await rotateSecret(
                                item.secret_id,
                                rotateValue,
                              );
                              if (result.status === "success")
                                setRotatingId(null);
                              return result;
                            }, "已轮换并写入审计。")
                          }
                        >
                          确认轮换
                        </button>
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <details className="market-columns">
        <summary>添加密钥</summary>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void run(async () => {
              const result = await createSecret(draft);
              if (result.status === "success")
                setDraft({ name: "", kind: "collector_token", value: "" });
              return result;
            }, "密钥已加密保存。");
          }}
        >
          <label>
            名称
            <input
              name="secret-name"
              autoComplete="off"
              value={draft.name}
              onChange={(event) =>
                setDraft({ ...draft, name: event.target.value })
              }
              required
              maxLength={64}
            />
          </label>
          <label>
            类型
            <select
              name="secret-kind"
              value={draft.kind}
              onChange={(event) =>
                setDraft({ ...draft, kind: event.target.value })
              }
            >
              {Object.entries(KIND_LABELS).map(([value, label]) => (
                <option value={value} key={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            密钥值
            <input
              type="password"
              name="secret-value"
              autoComplete="new-password"
              value={draft.value}
              onChange={(event) =>
                setDraft({ ...draft, value: event.target.value })
              }
              required
              minLength={8}
              maxLength={4096}
            />
          </label>
          <button
            className="button button-primary"
            type="submit"
            disabled={busy}
          >
            加密保存
          </button>
        </form>
      </details>
    </section>
  );
}
