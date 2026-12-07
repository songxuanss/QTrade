# Tasks: 盘中新鲜度闭市终态（F4）

- [x] 契约：`IntradayFreshnessSnapshot.status` 增加 `closed`；recovered notice 接受 closed 终态
- [x] `IntradayFreshnessRunner`：会话 oracle 注入、最近收盘点回退算法、状态优先级、日历失败回退
- [x] collector 装配：freshness runner 传入 intraday provider；freshness 循环日历失败降级
- [x] 调度尾窗：close+lag 内放行最后一次派发，保证最后一根 bar 可采集（含尾窗单测）
- [x] UI：面板「已收盘」标签
- [x] 测试：收盘/午休/次日/休市日 closed、缺 bar 仍 late、会话内阈值不变、日历失败回退、
  episode recovered、契约不变量（含 closed 必须超龄）
- [x] 回归：intraday/freshness PG 与单测 70 项零失败；web check 131 vitest
- [x] 迁移 0026：`intraday_freshness_snapshot_status_check` 接受 `closed`（collector 库与应用库均已应用）
- [x] 部署态验证：freshness API status=closed（最后 bar 15:00）、循环零 deferred、UI「已收盘 · 2026/12/7 15:00:00」；闭市不再新增 late episode
