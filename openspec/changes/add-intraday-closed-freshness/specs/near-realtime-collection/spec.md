# Delta: 近实时采集（闭市新鲜度终态）

## ADDED Requirements

### Requirement: 闭市时段新鲜度终态

盘中新鲜度 MUST 在市场闭市（收盘后、会话间歇、周末与休市日）识别“当日预期已满足”的
闭市终态 `closed`：当已归档的最后已收盘 bar 覆盖最近一个已结束会话的收盘点时，快照
状态 MUST 为 `closed` 而非 `late`；会话内的新鲜度阈值判定 MUST NOT 改变；闭市但最后
bar 缺失时 MUST 仍判 `late` 并告警；会话日历不可用时 MUST 回退纯阈值判定。

#### Scenario: 收盘后当日 bar 齐备

- **WHEN** 当日最后一根 bar 已归档且当前时间已过当日最后收盘点
- **THEN** 快照状态为 `closed`，不开启新的 late episode

#### Scenario: 会话间歇（午休）上午 bar 齐备

- **WHEN** 当前处于两个会话之间且上午最后一根 bar 已归档
- **THEN** 快照状态为 `closed`

#### Scenario: 次日开盘前与休市日

- **WHEN** 当前在下一交易日开盘前或休市日，且最近交易日最后 bar 已归档
- **THEN** 快照状态为 `closed`

#### Scenario: 闭市但最后 bar 缺失

- **WHEN** 已收盘但当日最后 bar 未归档
- **THEN** 快照状态为 `late` 并开启告警 episode

#### Scenario: 日历不可用

- **WHEN** 会话日历判定抛错
- **THEN** 评估回退为纯阈值逻辑，不进入 `closed`

#### Scenario: 闭市解除进行中的告警

- **WHEN** 存在打开的 late episode 且快照进入 `closed`
- **THEN** 该 episode 以 recovered 关闭，闭市时段不再开启新 episode

### Requirement: 闭市状态的可视化与契约一致性

新鲜度快照契约 MUST 接受 `closed` 状态且保持「current 必须年龄 ≤ 阈值」不变量；
盘中监控面板 MUST 为 `closed` 显示「已收盘」标签。

#### Scenario: 闭市快照通过契约校验

- **WHEN** 快照状态为 `closed` 且最后 bar 年龄超过会话阈值
- **THEN** 快照与 recovered notice 均通过契约校验

### Requirement: 收盘尾窗采集

盘中调度 MUST 在当日最后会话收盘后的供应商滞后窗口内允许最后一次采集派发，
使当日最后一根 bar 可被归档；尾窗之外的收盘后时段 MUST 仍为正常跳过。

#### Scenario: 尾窗内采集最后一根 bar

- **WHEN** 当前时间处于最后会话收盘与收盘+lag 之间
- **THEN** 调度生成覆盖当日最后一根 bar 的采集请求

#### Scenario: 尾窗之后恢复跳过

- **WHEN** 当前时间超过收盘+lag
- **THEN** 该时段不生成新的盘中采集请求

### Requirement: 新鲜度评估不被日历故障关闭

新鲜度评估循环 MUST 在会话日历查询失败时以本地自然日为覆盖窗口继续评估；
闭市判定的日历失败 MUST 回退纯阈值，二者均不得使新鲜度评估整体停摆。

#### Scenario: 日历 403 时评估继续

- **WHEN** 会话日历元数据不可用
- **THEN** 评估循环继续产出快照，且不进入 `closed`
