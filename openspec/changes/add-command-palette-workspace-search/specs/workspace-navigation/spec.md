# Delta: 命令面板工作区检索

## ADDED Requirements

### Requirement: 工作区订单只读检索

系统 MUST 提供工作区级订单检索端点，按标的或 intent 模糊匹配订单执行日志，
返回 intent_id、标的、状态与更新时间；读取 MUST 要求 workspace.read。

#### Scenario: 按标的检索订单

- **WHEN** 成员以标的代码检索订单
- **THEN** 返回匹配的 intent/标的/状态，无需逐运行时请求明细

#### Scenario: 越权不可读

- **WHEN** 未授权成员调用订单检索
- **THEN** 请求被拒绝

### Requirement: 命令面板聚合搜索

命令面板 MUST 支持标的、策略、告警、订单与工作区页面的统一检索；
策略命中跳转策略工作台，告警命中跳转告警详情，订单命中跳转交易执行。

#### Scenario: 策略与告警命中

- **WHEN** 用户输入策略名或告警标题
- **THEN** 列表出现对应深链结果

#### Scenario: 订单命中

- **WHEN** 用户输入订单标的代码
- **THEN** 列表出现订单结果并指向交易执行
