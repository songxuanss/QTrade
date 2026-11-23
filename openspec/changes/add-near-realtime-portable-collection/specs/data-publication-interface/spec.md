# Spec Delta

## ADDED Requirements

### Requirement: 盘中 provisional 观察
盘中采集产物 MUST 标记为 provisional 观察，携带粒度、滞后参数与新鲜度状态；provisional 观察 MUST NOT 作为不可变发布产物被导入为完整数据集，MUST NOT 成为冻结引用或实盘下单依据。界面 MUST 将其与定稿数据显式区分。

#### Scenario: 盘中查看观察数据
- **WHEN** 用户在盘中查看某标的的最新分钟观察
- **THEN** 界面标记 provisional、展示滞后与新鲜度，不显示为已定稿数据集

#### Scenario: 尝试冻结 provisional
- **WHEN** 消费者尝试将 provisional 观察作为冻结引用或完整数据集导入
- **THEN** 请求被拒绝并说明须等待定稿产物

### Requirement: 定稿产物可见性
定稿产物 MUST 进入既有幂等导入流程；采集完成、定稿、导入等待、导入失败与终端可见 MUST 分别表达。定稿导入后刷新 MUST 能在市场终端读取真实数据，旧冻结引用保持不变。

#### Scenario: 定稿到终端可见
- **WHEN** 收盘定稿产物生成且应用完成幂等导入
- **THEN** 刷新后市场终端展示该日真实分钟数据，状态链路可查询

#### Scenario: 定稿失败不冒充
- **WHEN** 定稿对账失败
- **THEN** 界面保留 provisional 标记与失败原因，不展示为已定稿或已导入