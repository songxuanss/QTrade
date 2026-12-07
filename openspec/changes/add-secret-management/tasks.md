# Tasks: 工作区密钥管理（RISK-07）

- [x] 域层：SecretMetadata/SecretVaultPort/输入校验/掩码/加密上下文
- [x] 应用层：SecretService（create/rotate/list/reveal/test），权限与测试状态持久化
- [x] 迁移 0044 + PostgresSecretVault（envelope only、乐观版本轮换、测试记录）
- [x] API：/api/v1/workspaces/{id}/secrets 列表/创建/轮换/测试 + 审计 + collector 真实探针
- [x] UI：设置页密钥管理面板（掩码表格/添加/轮换/测试内联结果）
- [x] 测试：服务单测 6 项（掩码/轮换/权限/校验/探针结果）、PG 存储 2 项（含迁移）
- [x] 门禁：ruff、mypy、web check 131 vitest、openspec strict、宪法检查
- [x] 部署态验证：设置页创建→掩码列表→真实令牌测试通过→无效令牌失败→轮换版本递增→审计可查
