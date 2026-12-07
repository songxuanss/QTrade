# Tasks: 告警维护窗口（ALERT-04 补全）

- [x] 域层：MaintenanceWindow + MaintenancePort（active_until）
- [x] 迁移 0045 + PostgresMaintenanceStore（列表/创建/停用/激活查询）
- [x] MaintenanceService（权限、创建/列表/停用）与 AlertEvaluationService silenced 并入
- [x] API：maintenance-windows 列表/创建/停用 + 审计；worker 装配 store
- [x] UI：告警中心维护窗口面板（列表/创建/停用，结果内联）
- [x] 测试：服务 4 项（含 silenced 实参捕获、越权、非法时间）、PG 存储 2 项
- [x] 门禁：ruff、mypy 360 文件、web check 131 vitest、openspec strict、宪法检查
- [x] 部署态验证：创建覆盖当前窗口→规则评估静默→停用后恢复→审计可查
