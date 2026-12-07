# Delta: 告警维护窗口

## ADDED Requirements

### Requirement: 维护窗口内的告警静默

工作区 MUST 支持带名称、理由与起止时间的维护窗口；启用窗口覆盖评估时刻时，
规则评估 MUST 以 silenced 模式产生告警（而非公开告警）；窗口外或停用后 MUST
恢复正常告警。

#### Scenario: 窗口内告警静默

- **WHEN** 存在启用且覆盖当前时间的维护窗口，规则条件被满足
- **THEN** 评估以 silenced 模式记录告警

#### Scenario: 窗口停用后恢复

- **WHEN** 维护窗口被停用或已过期，规则条件再次被满足
- **THEN** 评估恢复非静默告警

### Requirement: 维护窗口的管理与审计

维护窗口 MUST 支持创建、列表与停用；创建与停用 MUST 写入可查询的审计事件；
读取仅需 workspace.read，创建与停用 MUST 要求 alert_rule.write。

#### Scenario: 创建可审计

- **WHEN** 具备告警规则权限的成员创建窗口
- **THEN** 列表可见且审计出现 maintenance.create 事件

#### Scenario: 越权被拒绝

- **WHEN** 查看者创建或停用窗口
- **THEN** 请求被拒绝且不写入窗口

#### Scenario: 非法时间被拒绝

- **WHEN** 结束时间不晚于开始时间
- **THEN** 创建被拒绝

### Requirement: 维护窗口的可视化

告警中心 MUST 展示维护窗口列表（名称、理由、起止、启停）并提供创建与停用入口；
操作结果 MUST 内联披露。

#### Scenario: 面板展示与操作

- **WHEN** 用户打开告警中心的维护窗口面板并创建窗口
- **THEN** 列表出现该窗口，创建结果显示，停用后状态更新
