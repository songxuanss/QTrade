# Delta: 独立参数扫描

## ADDED Requirements

### Requirement: 参数网格展开与资源上限

回测 MUST 支持将冻结参数网格展开为独立运行；网格最多 8 个参数、每参数最多 50 个候选，
展开后运行数超过 50 时 MUST 整体拒绝。所有组合 MUST 先经版本 schema 校验，
任一不合法 MUST 整体拒绝且不产生任何运行。

#### Scenario: 网格展开为独立运行

- **WHEN** 提交 fast=[3,5]、slow=[10,20] 的参数扫描
- **THEN** 产生 4 个独立回测运行，各自携带合并后的冻结参数

#### Scenario: 超过运行上限

- **WHEN** 展开组合数超过 50
- **THEN** 整体拒绝且不创建任何运行

#### Scenario: 不合法组合中止

- **WHEN** 任一组合不满足参数 schema
- **THEN** 整体拒绝且不创建任何运行

#### Scenario: 空网格

- **WHEN** 参数网格为空
- **THEN** 请求被拒绝

### Requirement: 参数扫描的可视化与审计

回测实验 MUST 提供参数扫描入口并内联披露排队结果；每个扫描运行 MUST 写入
backtest.sweep 审计事件。

#### Scenario: 提交扫描后可见

- **WHEN** 用户提交参数扫描
- **THEN** 页面显示排队运行数，最近任务可查看进度
