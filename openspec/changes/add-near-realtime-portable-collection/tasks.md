# Tasks

## 1. 证据探测（先行）

- [x] 1.1 扩展 `scripts/probe-data-capabilities.py` 盘后探测项（当日分钟覆盖、证书限流档位、全市场接口权限、1m Pro）并执行；验证：`.tools/data-probe` 生成脱敏不可变样本与报告，输出无凭证，各项 outcome 为 sample_returned 或 not_verified
- [x] 1.2 盘中探测（latest 是否含未收盘 bar、实际滞后、分钟更新节奏），在交易时段执行并冻结 lag/pace 参数建议；验证：证据文件含观测滞后与时间窗口，参数建议写入证据报告；非交易时段执行须显式记录阻塞而非猜测

## 2. 盘中调度策略（packages/data-core）

- [x] 2.1 实现 `IntradayBarSchedulePolicy` 会话判定（交易日历/节假日/午间休市）与按粒度 cadence；验证：pytest 覆盖节假日跳过、午间暂停、日历缺失拒绝启用
- [x] 2.2 实现已收盘 bar 过滤（bar_end ≤ now − lag）与 lag 证据闸门；验证：单测覆盖未收盘 bar 排除、无证据启用被拒绝并披露
- [x] 2.3 盘中预算核算（池×粒度×窗口）与策略层 pace 守卫（interval ≥ bar 周期），超预算走 UsageDenied → deferred；验证：预算估算单测（100股 5m=4800、1m=24000）、pace 守卫拒绝测试、既有 usage deferred/重试测试通过

## 3. 来源适配器（adapters/mairui、adapters/data_mairui）

- [x] 3.1 实现 latest bar 方法（含 Pro 1m 路径）并复用既有 bar 转换；验证：适配器契约测试以探测样本形状为 fixture 通过，真实样本交叉核对记录在证据目录
- [x] 3.2 盘中发布窗口证据与 history 定稿/补缺范围语义；验证：测试覆盖定稿以 history 为权威、补缺范围半开 UTC 口径

## 4. 归档与幂等（apps/collector）

- [x] 4.1 微批次追加与（标的、粒度、时间戳）幂等去重；验证：集成测试重叠轮询只归档一次、覆盖不重复计数
- [x] 4.2 盘中进程中断/租约过期恢复；验证：kill-restart 测试恢复未完成窗口、无重复产物、缺口可查询
- [x] 4.3 Collector 盘中装配：独立 pace 配置 `COLLECTOR_INTRADAY_INTERVAL_SECONDS`（启动校验）、`IntradayBarSchedulePolicy` 接线与盘中派发任务；验证：配置校验测试、真实 PG 编排端到端（受控来源）通过；真实来源全链路见 9.1

## 5. provisional 发布与定稿

- [x] 5.1 provisional 观察通道（粒度/lag/freshness 元数据），拒绝冻结引用与完整数据集导入；验证：契约测试拒绝 provisional 冻结/导入并说明须等待定稿
- [x] 5.2 收盘定稿对账 job：一致生成带摘要不可变产物，不一致显式失败保留双方证据；验证：集成测试覆盖一致/不一致两条路径与摘要校验
- [x] 5.3 应用侧幂等导入与状态链（采集完成/定稿/导入等待/导入失败/终端可见）；验证：刷新后市场终端读取真实分钟数据，旧冻结引用不变

## 6. 新鲜度与告警

- [x] 6.1 freshness 按粒度参数化并暴露每标的最后已收盘 bar 时间；验证：各粒度阈值单测与状态查询测试通过
- [x] 6.2 新鲜度告警闭环（stale → 事件 → 告警消费 → 恢复）；验证：真实 PG 分段全链路（runner→store→claim/ack→告警/通知持久化，重放不重复、过期租约无副作用）；部署进程级 e2e 见 9.1

## 7. 独立部署与可迁移

- [x] 7.1 远程部署 TLS 覆盖（Caddy 示例）与 runbook（token、NTP、出站-only）；验证：明文远程连接拒绝测试通过，runbook 命令在双网络环境可复现
- [x] 7.2 跨机健康/freshness 监控与离线披露；验证：停 collector 测试应用侧披露离线与滞后范围，恢复可查询
- [x] 7.3 导出/校验/迁移脚本（逐文件 sha256 清单、缺件拒绝）；验证：导出-校验通过，仅归档迁移被拒绝测试通过
- [x] 7.4 换机恢复演练（空环境恢复 → 幂等续跑 → 应用切 URL/token）；验证：演练记录产物不重复、计划状态恢复、应用经发布接口继续消费

## 8. UI 披露（apps/web）

- [x] 8.1 盘中 provisional/定稿/freshness 状态面板（桌面+移动）；验证：Playwright 双视口测试通过，刷新后状态保留
- [x] 8.2 拒绝路径披露（无证据阻塞/预算延迟/定稿失败）；验证：UI 测试展示阻塞原因与受影响范围，无虚假成功

## 9. 端到端验收（仅集成）

- [ ] 9.1 真实来源全链路验收：任务创建 → 盘中调度 → 非空归档 → 定稿 → 导入 → 刷新后终端可见；验证：验收脚本通过，覆盖矩阵更新并区分 real/fixture/blocked
- [x] 9.2 宪法门禁与回归；验证：`uv run --locked python scripts/check_constitution.py`、架构检查、web check 全部通过；pytest 全量与 adf80b5 基线失败集合一致（5 个 research_replay 预存共享库顺序问题，基线 worktree 对照确认），新增/改动区域全绿

## Workflow follow-up

- 满足项目评审要求后归档本变更（`openspec archive`）。
- 归档后复核主规格与证据目录一致性。