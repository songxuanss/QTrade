# Proposal: 盘中新鲜度闭市终态（F4）

## Why

当前 freshness 只按“最后已收盘 bar 年龄 > 阈值”判 late，导致三类每日误报（告警流
11-24 起每日可见）：收盘后 15:06 告警、次日 09:40 恢复；午休 11:36 告警、13:10 恢复；
周末/假日持续 late。闭市时段本就不会有新 bar，这些告警是纯噪音，掩盖真实事故。

## What

- 新鲜度快照新增 `closed` 状态（契约 Literal 扩展）：市场闭市（收盘后、会话间歇、
  周末/假日）且已归档 bar 覆盖最近一个已结束会话的收盘点时，覆盖即为当日预期。
- 会话内逻辑不变：新鲜仍 current，超龄仍 late；闭市但最后 bar 缺失仍 late。
- 日历/会话判定失败时回退纯阈值（宁可保留旧误报也不掩盖真实事故）。
- 打开的 late episode 在进入 closed 时按 recovered 关闭；告警不再每日空转。
- UI 面板新增「已收盘」标签。

## Impact

- 契约：`IntradayFreshnessSnapshot.status` 增加 `closed`；recovered notice 允许 closed 终态。
- 实现：`IntradayFreshnessRunner` 注入会话 oracle（复用 `IntradaySessionProvider`），
  collector 装配处传入 intraday provider。
- 无数据库迁移；不改动调度与定稿行为。
