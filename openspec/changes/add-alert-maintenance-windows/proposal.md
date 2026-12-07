# Proposal: 告警维护窗口（ALERT-04 补全）

## Why

去重/冷却/单条静默已具备，但计划内停机、发布或数据修复期间，规则评估仍会持续产生
告警，造成可预期的噪音。backlog 将维护窗口列为 P0 静默能力的一部分。

## What

- 新增工作区级维护窗口：名称、理由、起止时间、启停状态；启用期间规则评估产生的
  新告警自动静默（沿用既有 silenced 决策语义）。
- 管理操作：创建、列表、停用；全部写入审计（maintenance.create/disable）。
- 权限：读取需 workspace.read；创建/停用需 alert_rule.write。
- UI：告警中心新增「维护窗口」面板（列表/创建/停用，状态内联披露）。
- 不抑制 episode 级数据新鲜度事件（那是采集健康而非规则告警）；不伪造静默结果。

## Impact

- 迁移 `0045_maintenance_windows`（qtrade.maintenance_window）。
- `AlertEvaluationService` 注入可选 `MaintenancePort`，在规则评估前将 active 窗口并入
  silenced 判定；worker 装配该 store。
- 新 domain/application/postgres/api/web 切片与单元、PG 测试。
