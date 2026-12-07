# Delta: 密钥管理

## ADDED Requirements

### Requirement: 加密存储与掩码展示

工作区密钥 MUST 以 AES-256-GCM 加密存储，加密上下文绑定工作区、密钥 ID 与版本；
任何列表/详情读取 MUST 只返回名称、类型、版本、掩码提示（末 4 位）与测试状态，
MUST NOT 通过 HTTP 返回密钥值。

#### Scenario: 创建后仅掩码可见

- **WHEN** 管理员创建密钥并读取列表
- **THEN** 列表包含掩码提示与版本，响应体不包含密钥明文

### Requirement: 轮换与审计

密钥轮换 MUST 递增版本并重新加密；创建、轮换与连接测试 MUST 写入可查询的审计事件。

#### Scenario: 轮换产生新版本

- **WHEN** 管理员对既有密钥执行轮换
- **THEN** 版本号递增、掩码更新，审计中出现 secret.rotate 事件
- **AND** 旧版本密文不再可用

### Requirement: 连接测试的真实性

采集服务令牌 MUST 支持真实在线测试（对采集服务鉴权端点探测）；不支持的类型 MUST
明确返回「暂不支持在线测试」，MUST NOT 伪造通过结果。

#### Scenario: 有效令牌通过

- **WHEN** 使用有效采集服务令牌执行测试
- **THEN** 测试状态为通过并记录时间

#### Scenario: 无效令牌被拒

- **WHEN** 使用采集服务拒绝的令牌执行测试
- **THEN** 测试状态为失败并给出轮换建议

#### Scenario: 不支持的类型

- **WHEN** 对未配置在线探测的类型执行测试
- **THEN** 状态为 unavailable 并明确说明不支持

### Requirement: 密钥管理权限

密钥管理（读取列表、创建、轮换、测试）MUST 仅授予具备 credential.manage 权限的角色。

#### Scenario: 非管理员被拒绝

- **WHEN** 查看者或分析员调用任意密钥管理端点
- **THEN** 请求被拒绝且不泄露任何密钥元数据
