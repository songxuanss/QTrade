# 并行部署对照验证清单

两套独立栈同时运行，数据/网络/卷完全隔离，供逐项对照验证差异。共享基础设施仅 SSO（3121，两个独立 OIDC 客户端）与 MaiRui 证书。

## 入口

| 组件 | QTrade_v1（基线） | QTrade（本树，intraday） |
| --- | --- | --- |
| Web UI | http://127.0.0.1:13000 | http://127.0.0.1:13001 |
| API | http://127.0.0.1:3122（原生进程） | http://127.0.0.1:18001 |
| Collector | http://127.0.0.1:18100 | http://127.0.0.1:18101 |
| Collector DB | 127.0.0.1:15436 | 127.0.0.1:15437 |
| compose 项目 | qtrade-collector / 手工 UI 栈 | qtrade-intraday-collector / qtrade-intraday |
| 登录 | qtrade-integration@example.test（密码见 `.tools/verification-local/LOGIN.txt`） | 同一用户，密码见 `.tools/sso-local/state.json`（私有） |

## 功能差异对照

| 能力 | v1 | 本树 | 验证入口 |
| --- | --- | --- | --- |
| 计划执行反馈（schedule execution feedback） | ✅ | ✅（2026-12-02 合并 `955c568f`） | 计划运行后查反馈字段 |
| 研究响应失败记录（research response failures） | ✅ | ✅（同上合并） | 研究采集失败路径 |
| 日线自动更新计划 | ✅ | ✅ | 数据工作台 → 来源与新鲜度 → 自动更新 |
| **盘中分钟采集 lane**（intraday cadence + 已收盘过滤 + lag 证据闸门） | ❌ | ✅ | API `POST /v1/schedules`（cadence=intraday, interval_minutes=5）；无 lag 证据时启用被拒 |
| **按粒度 freshness + 告警闭环** | ❌ | ✅ | `GET /v1/intraday/freshness`；notice claim/ack；worker 告警事件 `collection.freshness.intraday.*` |
| **收盘定稿对账**（provisional→finalized，冲突 fail-closed） | ❌ | ✅ | `GET /v1/intraday/finalizations`；17:10 后自动触发 |
| **provisional 导入状态链**（pending/visible/failed/provisional） | 部分 | ✅ | 数据工作台任务结果 consumer 状态 |
| **盘中监控面板**（桌面+移动） | ❌ | ✅ | UI 13001 → 数据 → 来源与新鲜度 → 自动更新（有盘中数据时显示） |
| **可迁移工具**（export/verify/migrate + sha256 清单） | ❌ | ✅ | `scripts/collector-portability.py` |
| 远程 TLS 部署覆盖 + runbook | ❌ | ✅ | `compose.collector.remote.yaml`、`docs/operations/COLLECTOR-REMOTE-DEPLOYMENT.md` |
| 迁移谱系 | 0023/0024 | 0023/0024/**0025** | 两库 `qtrade_data.schema_migration` |

## 盘中实测证据（2026-11-24 下午盘）

- latest 5m 返回**当前未收盘 bar**（label 超前墙钟）；已收盘过滤按设计排除。
- 14:05–14:10 bar 于 14:10:17.1 首现 → 供应商滞后 ≈17.1s；部署 `COLLECTOR_INTRADAY_LAG_SECONDS=60`（含余量）。
- 证据：`.tools/data-probe/intraday-lag-60bf3f9c19e1b128.json`（私有，不入库）。

## 逐项验证建议

1. **隔离性**：两栈各自建计划/下载，互不可见（不同库/网络）。
2. **盘中 lane**（仅本树）：交易时段经 18001 API 建 intraday 计划（需工作区 manage 权限）→ 观察 18101 归档增长 → freshness 状态 → 17:10 后定稿报告 → 13001 UI 面板。
3. **证据闸门**（仅本树）：未配 lag 证据的 collector 启用 intraday 计划 → 明确拒绝（unverified）。
4. **迁移演练**（仅本树）：对 18101 栈跑 export → verify → migrate 到空库 → 续跑不重复。
5. **feedback 差异**（仅 v1）：计划执行后查 v1 的反馈字段，本树无对应字段。
6. **告警闭环**（仅本树）：盘中停 collector → freshness late → 告警事件；恢复 → recovered。

## 边界

- 两栈均 `QTRADE_LIVE_TRADING_ENABLED=false`，不接实盘。
- 本树 UI 栈经 `compose.parallel.yaml` 端口错开；v1 手工栈未改动。
- 盘中验证须在交易时段（A 股 09:30–11:30 / 13:00–15:00 北京时间）。