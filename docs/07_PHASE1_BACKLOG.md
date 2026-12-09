# QTrade Phase 1 Backlog（2026-12-04 全面清理版）

> 本文档已从“规划背景”改为**真实状态板**：逐项对照代码、测试与 2026-12-02/04 部署态
> 浏览器实测给出结论。权威需求仍以 `openspec/changes/` 为准；本表状态不替代 OpenSpec
> 验收，证据列注明是部署态实测还是代码/测试证据。
>
> 状态定义：✅ 已交付（证据见列）｜🔧 部分交付（缺口与处置见列）｜📋 未实施·有计划
> ｜⛔ 明确不做（附理由）。**不把未完成标为完成。**

优先级定义：P0 一期 GA 必须；P1 一期目标，资源允许则交付；P2 可延期，保留架构扩展点。

## 清理总览

| 分类 | 数量 | 说明 |
| --- | --- | --- |
| ✅ 已交付 | 63 | 共 78 项；近期 F1/RISK-07/OPS-05/ALERT-04/STRAT-10/UI-02/STRAT-14 解锁 |
| 🔧 部分交付 | 6 | 每项列出具体缺口与下一步 |
| 📋 未实施·有计划 | 8 | 均 P1/P2，附触发条件 |
| ⛔ 明确不做 | 1 | TRADE-10 真实券商（一期不接实盘） |

### 本轮实际修复

- **F1 / STRAT-06（P0 缺陷，已修并部署验证）**：回测提交对任意默认区间必 400。根因是
  BFF 容器 TZ=UTC 解析浏览器 datetime-local 墙钟串，窗口偏移 +8h 致默认结束时间超出
  数据集边界。修复：`wallClockToUtcIso` 在浏览器侧转 ISO（workbench + walk-forward
  预览/运行），vitest 锁定 Asia/Shanghai↔数据集边界语义；BFF/API 增加拒绝原因日志，
  范围报错携带请求与数据集边界。提交 `d0af87b0`。部署态 Run 97231de2 完成 100%，
  报告含指标/权益曲线/回撤/CSV/HTML/PDF 导出。

### 下一修复项（已排期，非本轮完成）

- **F4 / DATA-06 衍生（收盘后 freshness 误报）**：每天 15:06 触发「盘中数据新鲜度异常」、
  次日 09:40「恢复」（11-24 起告警流每日如此）。最小正确修法：会话收盘且最后已收盘 bar
  已覆盖当日最后一根时判 current（语义即“数据已达当日预期”，契约 Literal 不变），
  15:06 不再开 episode、次日无恢复噪音；盘中逻辑不变，最后 bar 缺失仍判 late。
  约束：假日判定依赖交易日历，而 MaiRui 元数据通道当前 403（F2），因此先实现
  「当日收盘后 + 周末」闭市判定，假日仍按现状并文档披露；日历通道恢复后补假日。
  实施须新建 OpenSpec delta（intraday freshness 闭市态），含 UI 文案与告警回归测试。

## Epic 1：项目基础与 SSO

| ID | 状态 | 证据 | 缺口/处置 |
| --- | --- | --- | --- |
| AUTH-01 | ✅ | `.github/workflows/ci.yml`（ruff/mypy/arch/pytest/web check/build/e2e/auth） | — |
| AUTH-02 | ✅ | `apps/web/src/features/auth/oidc.ts`；本地+并行 OIDC client（部署态登录实测） | — |
| AUTH-03 | ✅ | `oidc.ts`/`transaction.ts`；auth e2e login.spec（state/nonce/错误路径） | — |
| AUTH-04 | ✅ | `features/auth/server.ts` BFF；token 服务端持有，HttpOnly cookie（部署态实测） | — |
| AUTH-05 | ✅ | `features/auth/backchannel.ts`、`qtrade_api/logout_bridge.py`、`tests/test_logout_bridge.py` | — |
| AUTH-06 | ✅ | 个人工作区自动创建（部署态）；`test_sessions.py`/`test_identity.py` | — |
| AUTH-07 | ✅ | `qtrade_api/security.py` Permission 体系；`test_workspace_access.py`、`test_http_authorization_architecture.py` | — |
| AUTH-08 | ✅ | `test_audit.py`/`test_audit_query.py`；/workspace/audit 页面 | — |

## Epic 2：数据采集与资产主数据

| ID | 状态 | 证据 | 缺口/处置 |
| --- | --- | --- | --- |
| DATA-01 | ✅ | `test_instruments.py`；标的目录/精度/时段管理 | — |
| DATA-02 | ✅ | `test_calendars.py`、`schedule_clock.py`；日线计划按日历休市跳过 | — |
| DATA-03 | ✅ | MaiRui 历史采集 + 独立 collector；幂等分段/断点续采（部署态全链路实测） | — |
| DATA-04 | 🔧 | `apps/realtime`、WS 心跳/重连、`test_realtime.py` | 真实行情源未配置（部署态明确披露）；配置真实 feed 后验收心跳/序号检查 |
| DATA-05 | ✅ | 标的名称/行业/主题/指数成分（股票池目录，部署态） | — |
| DATA-06 | ✅ | 质量规则+按粒度 freshness+告警闭环（部署态告警实测） | 衍生缺陷 F4 见上方“下一修复项” |
| DATA-07 | ✅ | 不可变归档 SHA-256 + publication/批次血缘（部署态实测）；`test_lineage.py` | — |
| DATA-08 | ✅ | 数据工作台任务状态/错误/重跑/补采（部署态实测） | — |
| DATA-09 | 🔧 | 逐笔下载与归档窗口限制（`test_mairui_ticks.py`、逐笔入口） | order book snapshot 未做，P1 随真实 feed 评估 |
| DATA-10 | 📋 | collector-portability CLI 覆盖采集侧导出 | 通用数据导出 API（权限/限额/审计）P2，触发：外部系统对接需求 |

## Epic 3：专业分析工作台

| ID | 状态 | 证据 | 缺口/处置 |
| --- | --- | --- | --- |
| UI-01 | ✅ | 全局 shell 暗色/响应式/错误边界；baseline e2e 7/7 | — |
| UI-02 | ✅ | `workbench/command-palette.tsx` + 工作区订单只读检索端点 | 部署态实测：策略/告警命中，订单端点被调用；标的命中取决于 Instrument Master 是否导入（当前为空，数据状态非缺陷） |
| UI-03 | ✅ | Market Watch 自选/排序/列配置（部署态实测，含报价网格化改造） | — |
| UI-04 | ✅ | K 线周期切换/成交量/MA/EMA/BOLL/缩放（部署态实测） | — |
| UI-05 | ✅ | `test_indicators.py`；图表 MA20/EMA20/BOLL20 | — |
| UI-06 | 🔧 | 自选与列配置 localStorage 持久化（部署态刷新实测） | 布局/筛选全量工作区保存未做（P1，裁剪顺序第 6 位） |
| UI-07 | 📋 | — | 标的分析页（收益/波动/相关/成交异常）P1，触发：研究流需要单标的画像时立项 |
| UI-08 | 🔧 | realtime 服务 + 断线提示/重连（fixture 下“行情推送正常”） | 真实 feed 未配置，<1s 延迟未验证；与 DATA-04 同项验收 |

## Epic 4：告警中心

| ID | 状态 | 证据 | 缺口/处置 |
| --- | --- | --- | --- |
| ALERT-01 | ✅ | 规则模型 + 创建表单（条件/级别/冷却，部署态） | — |
| ALERT-02 | 🔧 | 规则引擎+手动评估；数据事件实时告警（freshness 警告/恢复部署态实测） | 市场/风险事件的实时评估依赖 DATA-04 feed 与交易流，证据为测试级 |
| ALERT-03 | ✅ | 收件箱列表/详情/确认/认领/关闭（部署态认领+确认实测） | — |
| ALERT-04 | ✅ | 冷却/静默/episode 去重 + 维护窗口（`add-alert-maintenance-windows`） | 部署态实测：窗口内规则告警被抑制、停用后恢复 open、审计 maintenance.create/disable |
| ALERT-05 | 🔧 | `adapters/notifications` + `test_notifications.py` | SMTP/Webhook 环境变量当前为空，真实发送未验证；配置后做连通性验收 |
| ALERT-06 | 📋 | — | Telegram/Slack：按既定裁剪顺序第 1 位延期，站内+Email/Webhook 先行 |
| ALERT-07 | ✅ | 触发时上下文快照（部署态告警详情 JSON 实测） | — |
| ALERT-08 | 📋 | — | 告警统计报表 P2，触发：运营复盘需求 |

## Epic 5：策略与回测

| ID | 状态 | 证据 | 缺口/处置 |
| --- | --- | --- | --- |
| STRAT-01 | ✅ | 不可变版本+lifecycle draft→validated（部署态实测） | — |
| STRAT-02 | ✅ | Monaco（copy-monaco 构建集成、只读版本视图） | — |
| STRAT-03 | ✅ | 参数 schema 表单校验（部署态 draft→validated 实测） | — |
| STRAT-04 | ✅ | 静态校验 429 节点（部署态）；`test_strategy_static_validation.py` | — |
| STRAT-05 | ✅ | 20 个模板（趋势/反转/横截面/实战/基准，部署态） | — |
| STRAT-06 | ✅ | **本轮 F1 修复**；Run 97231de2 完成 100%（部署态）；队列/进度/取消/重试测试 | — |
| STRAT-07 | ✅ | 成本/滑点/延迟模型配置+报告披露（cost.v1，部署态表单与报告） | — |
| STRAT-08 | ✅ | 报告指标/权益/回撤/交易明细（部署态报告实测）；`test_backtest_metrics.py` | — |
| STRAT-09 | ✅ | 多 run 对比（comparison.tsx、/backtests/compare） | — |
| STRAT-10 | ✅ | 独立参数扫描（create_sweep + /backtests/sweep + 面板，50 运行上限） | 部署态实测：fast[3,5]×slow[10,20] → 4 运行全部完成；上限/非法/空网格/去重测试 |
| STRAT-11 | ✅ | Walk-forward 切分/逐窗执行（UI+测试） | — |
| STRAT-12 | ✅ | 报告 CSV/HTML/打印 PDF（部署态按钮）；`qtrade_application/backtest_export.py` + 测试 | — |
| STRAT-13 | 📋 | 设计要点记录（executor 任务协议、local-only placement） | P2：实施前另立 OpenSpec change；触发：回测常态化或云资源受限 |
| STRAT-14 | ✅ | 策略公式 DSL（免代码）：解析/校验/编译为 runner 契约，DSL 原文嵌入版本 | `add-strategy-dsl`；部署态与模板订单流完全一致（25 单/0 成交/同权益） |

## Epic 6：Paper / Live 交易

| ID | 状态 | 证据 | 缺口/处置 |
| --- | --- | --- | --- |
| TRADE-01 | ✅ | `qtrade_domain/orders.py` + 适配器抽象（mock/paper） | — |
| TRADE-02 | ✅ | `qtrade_domain/paper_matching.py`、`test_paper_runtime.py` | — |
| TRADE-03 | ✅ | 订单生命周期（`test_orders.py`） | — |
| TRADE-04 | ✅ | 幂等下单（`test_orders.py`） | — |
| TRADE-05 | ✅ | 账户/持仓同步与恢复（`test_portfolio.py`/`test_paper_runtime.py`） | — |
| TRADE-06 | ✅ | 对账（`test_reconciliation.py`） | — |
| TRADE-07 | ✅ | `QTRADE_LIVE_TRADING_ENABLED=false` 默认关（部署态“实盘已关闭”）；`test_live_launch.py` | — |
| TRADE-08 | ✅ | 审批+二次确认（runtime_controls auth e2e：停止需键入确认；策略审批记录） | — |
| TRADE-09 | ✅ | kill switch/暂停（`test_kill_switch.py`/`test_kill_switch_api.py`） | — |
| TRADE-10 | ⛔ | 无真实券商适配器 | 一期明确不接实盘；启用前须另行建立实盘项目管控（审批/灰度/对账演练） |
| TRADE-11 | ✅ | 交易执行控制台（部署态：运行时状态/安全门控披露） | — |

## Epic 7：风控与审计

| ID | 状态 | 证据 | 缺口/处置 |
| --- | --- | --- | --- |
| RISK-01 | ✅ | 三层限额模型（`test_risk_engine.py`） | — |
| RISK-02 | ✅ | 预交易检查链（risk engine + orders） | — |
| RISK-03 | ✅ | 风险事件认领/备注/关闭（risk/panel + `test_risk_api.py`） | — |
| RISK-04 | ✅ | 回撤/亏损熔断（`test_risk_engine.py`） | — |
| RISK-05 | ✅ | 风险面板（risk/panel.tsx） | 部署态 UI 本轮未单独截图，证据为代码+测试 |
| RISK-06 | ✅ | 审计过滤/导出（/workspace/audit/export、`test_audit_query.py`） | — |
| RISK-07 | ✅ | `adapters/crypto/tokens.py` + 0044 迁移 + SecretService/API + 设置页密钥管理面板 | 部署态实测：掩码列表/真实令牌测试通过/无效令牌失败/轮换 v2/审计 secret.create·rotate·test（`389f1f1f`） |

## Epic 8：运维与质量

| ID | 状态 | 证据 | 缺口/处置 |
| --- | --- | --- | --- |
| OPS-01 | ✅ | compose 一键栈 + CI Compose job；并行/精简/独立 collector 部署形态 | — |
| OPS-02 | ✅ | 迁移账本+新版本 fail-closed（部署日实测）；`test_migrations.py`/`test_release_migration_job.py` | 前向迁移设计；回滚靠备份恢复（见 OPS-05） |
| OPS-03 | ✅ | 结构化日志+trace id（部署日实测）；本轮新增回测拒绝原因日志 | — |
| OPS-04 | ✅ | /health /ready + 系统健康页 + `test_observability.py` | — |
| OPS-05 | ✅ | 备份工具 `scripts/backup-databases.py` + 三库恢复演练（2026-12-07，账本与行数一致） | runbook `docs/operations/BACKUP-RESTORE.md`；每日定时由部署方 cron/systemd 承接 |
| OPS-06 | ✅ | `.github/workflows/ci.yml` 全链路 | — |
| OPS-07 | ✅ | 固定回归基线（`docs/testing/FOUNDATION.md`、覆盖台账 1/5/20 年基线记录） | — |
| OPS-08 | ✅ | 部署/远程 collector/事故/发布 runbook（docs/operations/） | 券商断连 runbook 随 TRADE-10 立项补充 |

## Epic 9：开源组件化集成（P2，架构扩展点）

原则不变（宪法 A3）：外部引擎/SDK 只允许出现在 `adapters/`，核心仅依赖 Port；
输出转标准结果并带不可变 manifest（A7），架构检查强制。

| ID | 状态 | 证据 | 处置 |
| --- | --- | --- | --- |
| OSS-01 Qlib | 📋 | `docs/adr/0002-qlib-as-optional-research-adapter.md` | 触发：本地因子/ML 研究需求超过现有研究契约；先写 PoC adapter+A3 检查 |
| OSS-02 LEAN/Nautilus | 📋 | `docs/adr/0004-nautilustrader-for-tick-first-engine.md` | 触发：tick-first 回测常态化；独立进程+标准撮合输出 |
| OSS-03 akshare/tushare | 📋 | — | 触发：MaiRui 权限/配额受限（F2 元数据 403 已是一个信号）；能力目录先行，未验证权限不启用按钮 |
| OSS-04 ADR | ✅ | `docs/adr/0001..0004`（ports/market-data/qlib/nautilus，含边界与回退） | 新组件引入时同步补 ADR |

## 处置清单（未关闭项的唯一权威队列）

| 优先级 | 事项 | 类型 | 下一步产物 |
| --- | --- | --- | --- |
| 高 | ~~F4 收盘后 freshness 误报~~ | ✅ 已交付 | `3c7decd8`：闭市终态 closed + 收盘尾窗 + 双层日历降级 + 迁移 0026；部署态 API/UI「已收盘」实证 |
| 高 | ~~RISK-07 密钥管理 UI~~ | ✅ 已交付 | `389f1f1f`：加密存储/掩码/真实测试/轮换审计，部署态实测通过 |
| 高 | DATA-04/UI-08 真实行情 feed | 外部依赖 | 提供可用 feed 配置后做心跳/延迟验收 |
| 中 | ALERT-05 真实通知通道验证 | 外部依赖 | 配置 SMTP/Webhook 后做发送追踪验收 |
| 中 | ~~OPS-05 应用库备份自动化~~ | ✅ 已交付 | `backup-databases.py` + 三库恢复演练 + runbook |
| 中 | ~~ALERT-04 维护窗口~~ | ✅ 已交付 | `add-alert-maintenance-windows`：窗口内告警静默、停用恢复、审计可查 |
| 中 | UI-02 命令面板扩展 | 体验 | 策略/订单/告警索引 |
| 中 | STRAT-10 独立参数扫描 | 功能补全 | 复用 walk-forward grid 契约+资源限制 |
| 低 | UI-06 工作区保存扩展 / DATA-09 order book / UI-07 标的分析页 / ALERT-06 Telegram/Slack / ALERT-08 告警报表 / DATA-10 导出 API / STRAT-13 混合执行 / OSS-01..03 | 延期 | 各按触发条件立项，不为做而做 |
| — | TRADE-10 真实券商 | 不做 | 一期不接实盘 |

## 一期裁剪顺序（保留原文）

1. Telegram / Slack 通知，保留站内 + Email / Webhook。
2. 参数扫描与 Walk-forward，保留单次回测。（现状：两者均已交付基础形态）
3. Tick / order book，保留 OHLCV。
4. 报告导出，保留页面报告。（现状：导出已交付）
5. 多市场，只保留一个市场。
6. UI 布局保存，保留基础布局。

不建议裁剪：SSO/权限/审计、数据质量、回测复现性、预交易风控、kill switch、
订单对账、密钥加密、观测与备份。
