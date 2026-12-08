# Proposal: 命令面板工作区检索（UI-02）

## Why

命令面板原本只能搜标的与页面；backlog 要求可搜索标的、策略、订单、告警。
策略与告警已由增量交付，订单需要工作区级只读检索端点以避免逐运行时明细 N+1。

## What

- 新增只读订单检索：`GET /workspaces/{id}/orders?query=...&limit=...`，基于订单执行日志
  按 instrument/intent 模糊匹配，权限 workspace.read，返回 intent/标的/状态/时间。
- 命令面板聚合搜索：策略按名称/ID、告警按标题/ID、订单经新端点；四类与标的/页面并列，
  深链到策略工作台、告警详情与交易执行。

## Impact

- 新只读查询适配器 `PostgresOrderSearch` + 路由，无迁移、无写路径变更。
- palette 增加订单类别；策略/告警沿用既有列表 helper（有界 200 条）。
