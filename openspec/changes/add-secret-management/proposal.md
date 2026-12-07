# Proposal: 工作区密钥管理（RISK-07）

## Why

凭证目前只存在于部署环境变量/私有文件中：没有加密入库、掩码展示、连接测试与轮换审计的
产品化能力。backlog 将密钥管理列为 P0（不建议裁剪项之一）。

## What

- 新增工作区级密钥库：AES-256-GCM 加密存储（复用版本化 keyring，密钥上下文绑定
  workspace/secret/version），列表只返回掩码提示（末 4 位），值永不经 HTTP 读回。
- 支持类型：采集服务令牌、MaiRui 证书、SMTP 密码、Webhook 密钥、通用密钥。
- 轮换：版本递增 + 重新加密 + 审计事件（secret.create/rotate/test）。
- 连接测试：采集服务令牌走真实 collector 鉴权探测（200/422=通过，401/403=拒绝）；
  其他类型明确返回「暂不支持在线测试」，不伪造通过。
- 权限：`credential.manage`（管理员）；查看者/分析员/交易员均被拒绝。
- UI：工作区设置新增「密钥管理」面板（列表/添加/轮换/测试，结果内联披露）。

## Impact

- 迁移 `0044_secret_credentials`（qtrade.secret_credential，仅存 envelope 与掩码）。
- 新增 domain/application/postgres/api/web 五层切片与单元、PG 测试。
- 不改变任何现有凭证的消费路径（部署环境变量仍是运行时来源）；本库为管理面能力。
