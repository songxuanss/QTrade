# Tasks: 策略公式 DSL

- [x] 域层解析器/校验器/编译器/DSL 提取（strategy_dsl.py）
- [x] 生成代码嵌入 DSL_SOURCE；schema 自动生成；position/lot 默认项
- [x] API 创建接受 dsl_source，服务端编译，DSL 错误可读返回
- [x] UI 公式/代码切换 + 公式文本域 + 保存时编译
- [x] 测试：解析/schema/非法拒绝/warmup/None 传播/与模板交易序列等价（9 项）
- [x] 门禁：ruff、mypy 363 文件、web check 131 vitest、openspec strict、宪法检查
- [x] 部署态验证：公式策略创建→生命周期 validated→真实 worker 回测完成→与同参数模板订单流/权益完全一致
