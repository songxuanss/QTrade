# 9.1 验收记录：盘中实时采集全链路（2026-11-25）

并行栈（qtrade-intraday，13001/18001/18101）部署态端到端验证。

## 全链路证据

1. **任务创建与启用**：`9.1 定稿链路验证`（600519.SH，5m，intraday cadence）经 collector API 创建并 enabled。
2. **盘中调度**：intraday 策略在交易时段按 5m 网格派发，收盘槽位跳过（calendar_skipped）。
3. **非空 provisional 归档**：当日多批 parquet（raw+records），stage=provisional。
4. **freshness**：`current`，last_completed_bar 盘中推进（09:40 等），阈值 660s（含 lag 60s）。
5. **收盘定稿对账**：2026-11-25 报告 **matched=47、missing=1、conflicts=0**，provisional 观察与 history 定稿一致。
6. **导入**：`collector_import` = visible（无错误码）。
7. **终端数据**：`qtrade_market.market_bar` 600519.SH 5m 当日 **144 根**，刷新可读。
8. **provisional lag 证据**：当日 provisional 发布 `evidence.intraday_lag_seconds=60`（lag 注入修复在部署数据上验证）。
9. **UI**：双视口 Playwright 4/4（桌面披露、刷新持久、移动披露），记录 `.tools/verification-local/intraday-status-ui.json`。

## 验收中修复的缺陷

- 定稿循环缺 `usage_scope`（0d79311）
- 定稿产物未注册投递清单（0d79311）
- `collector_import` 状态约束缺 pending/provisional（迁移 0043）
- ad-hoc 定稿 part 被 worker 租约 complete() 挡住 → 新增 `complete_unleased`（8ccf1070）
- worker 执行的 provisional 缺 lag 元数据（9a13836）

## 覆盖矩阵更新

近实时采集流在 `docs/testing/COLLECTION-GOAL-COVERAGE.md` 记为 real 集成证据（真实 MaiRui 来源、真实 PG/Timescale、真实部署、真实 UI 双视口）。预存的 5 个 research_replay 共享库顺序失败与本变更无关（基线对照确认）。

## 边界

- 实盘关闭；provisional 数据不作下单依据。
- 证据文件与凭据私有（.tools/），不入库。