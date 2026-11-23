# Proposal: 近实时采集与可迁移独立部署

## Why

历史采集目前只有手动触发与日线定时更新，盘中数据缺口使告警与研究滞后于市场；应用服务器（2C4G）无法同时承载持续采集与在线服务，采集数据也缺少经验证的迁移与备份路径。MaiRui 文档声明分钟线盘中更新与最新 bar 接口，但按项目纪律须实测后才可宣称能力。

## What Changes

- 新增盘中分钟线采集 lane：交易日历感知，按粒度节奏轮询来源最新 bar 接口，只收已收盘 bar，微批次追加并按时间戳幂等去重；滞后参数以实测证据冻结。
- 盘中观察为 provisional；收盘后与历史接口对账定稿为不可变发布产物，QTrade 经现有发布契约幂等导入。
- freshness 按粒度参数化并接告警闭环；请求 pace 与每日信用预算按池规模×粒度治理，超限显式排队与披露。
- 新增数据可迁移操作：迁移单元 = 任务存储 dump + 不可变归档；导出/校验/迁移工具与 runbook；云盘/NAS 备份与恢复演练；搬往高性能服务器复用同一流程。
- 独立部署加固：远程采集强制 TLS + 服务 token，跨机健康与 freshness 监控，部署 runbook。
- 首个任务为有界活体探测（证书档位、latest 语义、盘中滞后、全市场权限）；无证据不启用对应能力。

## Capabilities

### New Capabilities

- `near-realtime-collection`: 会话感知的盘中分钟线采集、已收盘 bar 语义、节奏与预算治理、按粒度 freshness、收盘定稿对账。

### Modified Capabilities

- `independent-data-collection`: 新增数据可迁移与迁移校验、远程部署传输安全与跨机监控要求。
- `data-publication-interface`: 新增盘中 provisional 观察与定稿产物的区分及可见性要求。

## Impact

adapters/mairui 与 adapters/data_mairui（最新 bar 方法、盘中策略）、packages/data-core（调度策略/时钟/用量）、apps/collector（调度/freshness/路由）、apps/web（盘中状态与 freshness 披露）、compose.collector.yaml 及远程部署覆盖、scripts（探测扩展、导出/校验/迁移）、docs runbook。依赖 `add-portable-market-pool-collection`（在途）的股票池/campaign 底座，不重复其能力。

## Non-goals and Safety Boundaries

- 报价 lane（ssjy/全市场快照）与流式行情连接器二期再做；本轮不做盘中 tick 采集（来源盘中逐笔约 60 分钟更新，不构成近实时）。
- 不改动实盘执行；provisional 与滞后超限数据不得作为实盘下单依据。
- 不承诺全市场覆盖；池规模受预算与限流约束。来源凭证仅归采集运行环境，不进浏览器、日志、证据或提交。
- fixture 通过不代表真实来源就绪；无实测证据的能力显式阻塞并披露。

## Unresolved Material Assumptions

- latest 接口是否返回未收盘 bar、盘中实际滞后，须盘中实测；滞后参数取得证据后才冻结。
- 证书限流档位（300/1000/3000/6000 次/分）与全市场接口权限待探测；pace 以实测为准。
- 1m Pro 权限实际覆盖以下载结果为准，配置开关不伪造权限。
- 分钟线盘后定稿时点及其与历史接口的一致性待实测。
- 采集主机（第二台云 VM/本机）为运维决策，设计保持主机中立。

## 宪法对应

- A1：本变更即规格 delta，批准后实施。
- A2/A3：盘中采集经现有数据 Port；MaiRui HTTP 仅出现在 adapters。
- A6：探测与日志脱敏，凭证不入证据/提交。
- A7：定稿产物不可变且带摘要；provisional 观察不是冻结产物。
- A9：无证据能力显式阻塞；预算/限流失败披露。
- A10：provisional 与滞后超限数据不得作为实盘下单依据。
- A11：UTC 存储，Asia/Shanghai 会话与交易日历显式，不按自然日推算。
- A12：锁定工具链，不顺带升级运行时。
- A4/A5/A8 不涉及。