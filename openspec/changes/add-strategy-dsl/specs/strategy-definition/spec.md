# Delta: 策略公式 DSL

## ADDED Requirements

### Requirement: 公式 DSL 编译为受管策略

系统 MUST 支持以公式 DSL 定义策略并编译为隔离 runner 契约源码；DSL 原文 MUST
随版本不可变保存并可回溯；参数 schema MUST 由参数声明自动生成。

#### Scenario: 双均线公式可回测

- **WHEN** 用户以 MA/CROSS_ABOVE/CROSS_BELOW 公式创建策略并回测
- **THEN** 生成策略通过静态校验与沙箱执行，结果与等价 Python 模板一致

#### Scenario: 非法公式被拒绝

- **WHEN** 公式缺少 sell 规则、使用未知指标、首参非序列或重复声明
- **THEN** 创建被拒绝并返回可读的公式错误

#### Scenario: warmup 不产生信号

- **WHEN** 指标尚未满足最小样本
- **THEN** 条件为 None 不触发买卖

### Requirement: DSL 语义的因果性与安全性

指标 MUST 仅使用当前及历史 bar（因果）；表达式 MUST 限于白名单函数与运算符；
程序长度与语句数 MUST 有上限；生成代码 MUST 继续受静态校验与沙箱限制。

#### Scenario: 越界程序被拒绝

- **WHEN** 程序超过 4096 字符或 32 条语句
- **THEN** 解析被拒绝
