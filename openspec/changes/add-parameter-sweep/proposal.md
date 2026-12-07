# Proposal: 独立参数扫描（STRAT-10）

## Why

walk-forward 已支持按窗口的参数网格，但单次回测之外没有“不滚动窗口、直接展开一组
参数候选”的独立扫描入口。backlog 将其列为 P1（资源受限时可裁剪）。

## What

- `BacktestService.create_sweep`：把冻结参数网格展开为独立回测运行，硬上限 50 个运行；
  所有组合先经版本 schema 校验，任一不合法则整体拒绝，不产生部分提交。
- API：`POST /workspaces/{id}/backtests/sweep`（复用 BacktestInput + parameter_grid），
  每个运行写入 backtest.sweep 审计。
- UI：回测实验新增「参数扫描」面板（策略/版本/数据集/区间/资金/网格 JSON），
  结果内联披露，运行出现在最近任务。

## Impact

- 复用 `create()` 的完整校验与入队路径（数据集边界、生命周期、执行模型、参数 schema）。
- 无数据库迁移；grid 上限与单参数候选数上限防止资源失控。
