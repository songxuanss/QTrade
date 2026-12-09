# Proposal: 策略公式 DSL（免代码定义回测算法）

## Why

当前自定义策略必须写 Python。调研显示一线平台的“免代码但可自定义”档位是公式/DSL
（通达信/WorldQuant Alpha/Qlib 表达式），它在表达力、可审计性与安全性之间取得平衡。
模板+调参已覆盖零代码，代码覆盖全灵活，缺中间档。

## What

- 新增小型因果 DSL：序列（close/open/high/low/volume）、指标白名单
  （MA/EMA/RSI/BOLL_*/REF/CROSS_ABOVE/CROSS_BELOW）、算术/比较/逻辑、
  单条 buy 与 sell 规则、position 目标金额、可选带范围的参数声明。
- 编译器把 DSL 生成现有 runner 契约的 `qtrade.Strategy` 源码；DSL 原文以
  `DSL_SOURCE` 常量嵌入生成代码（版本不可变、可回溯），无需数据库迁移。
- 参数 schema 由参数声明自动生成（含 position_value/lot_size 默认项）。
- API 创建策略接受 `dsl_source`；服务端编译，DSL 错误以可读消息返回。
- UI 策略表单新增「Python 代码 / 公式（免代码）」切换；公式模式保存时服务端编译校验。
- 语义：指标因果计算、warmup 不足为 None 不产生信号、None 传播不触发交易、
  单标的单仓位、整手与目标金额 sizing 与模板一致。

## Impact

- 域层 `strategy_dsl.py`（解析/校验/编译/提取）；API 创建路径；web 表单切换。
- 版本/静态校验/沙箱/报告链路完全复用，隔离模型不变。
- 正确性证据：DSL 双均线与 shipped 模板 SMA 交叉在相同价格序列上交易序列一致。
