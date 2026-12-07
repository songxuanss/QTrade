# Tasks: 独立参数扫描（STRAT-10）

- [x] BacktestService.create_sweep：网格展开、schema 校验、50 运行硬上限、去重、先验后入队
- [x] API：POST /backtests/sweep + 每运行审计
- [x] UI：参数扫描面板（策略/版本/数据集/区间/资金/网格 JSON）+ 结果内联
- [x] 测试：展开 4 运行、上限拒绝、不合法中止、空网格、去重
- [x] 门禁：ruff、mypy 360 文件、web check 131 vitest、openspec strict、宪法检查
- [x] 部署态验证：fast[3,5]×slow[10,20] 提交产生 4 个运行并全部完成
