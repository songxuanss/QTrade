# 设计

## Context

动机见 proposal.md。现状约束：

- 调度机器已存在：`ScheduleRunner`（租约/catch-up/节假日跳过/暂停语义）、`DailyPriceSchedulePolicy`（仅 bars+1d，发布窗口 17:10）、`schedule_clock`、用量闸门与信用预算。盘中策略是同一 `SchedulePolicy` Port 的新实现，不另起调度器。
- 独立采集栈已存在：`compose.collector.yaml`（自有 DB/归档/token/scope），`COLLECTOR_ALLOW_HTTP=false` 默认；QTrade 经版本化发布契约幂等导入，不读采集私有表（已成规格）。
- 来源证据（文档，待实测）：`hsstock/latest/{code}/{period}/n?lt≤5` 实时返回最新 bar；`hsstock/pro/latest/.../1/n` 为 1m Pro；history 端点分钟级盘中更新（5m 每 5 分钟）；限流档位 300/1000/3000/6000 次/分。本机 licence 已配置、Pro 开关已开，权限覆盖未实测。
- 应用服务器目标 2C4G：实测整套栈空闲约 0.8GB，持续采集必须可外置。
- 探测工具已存在：`scripts/probe-data-capabilities.py`（有界、脱敏、不可变样本）。

## Goals / Non-Goals

**Goals:**

- 盘中分钟 lane 与既有日线 lane 共用调度/用量/归档/发布机器，新增代码集中在策略与适配器方法。
- 采集主机中立：任何具备 Docker 与出站 HTTPS 的主机可承载；换机 = 备份恢复同一流程。
- 所有能力参数（滞后、pace、档位）以活体证据冻结，可回退到仅日线模式。

**Non-Goals:**

- 报价 lane（ssjy/全市场快照）与流式连接器：二期，复用本设计的 pace/预算框架。
- 盘中 tick 采集：来源盘中逐笔约 60 分钟更新，不构成近实时。
- 采集侧 UI 重构：仅增加盘中状态与 freshness 披露。

## Decisions

### D1 分钟 lane 用 latest 轮询，history 做定稿与补缺

按粒度周期轮询 latest（lt≤5，请求小、天然幂等）；收盘后以 history 区间为定稿权威并回补缺口。备选：盘中直接轮询 history 区间—— payload 大、复用月分区逻辑无收益，弃。快照差分造 bar——还原不出分钟高低点，弃。

### D2 只收已收盘 bar，滞后参数证据化

归档过滤条件 `bar_end ≤ now − lag`，lag 来自盘中探测（latest 是否含未收盘 bar、实际滞后）。证据取得前能力阻塞（A9）。备选：收当前 bar 并标记 provisional——引入修订语义、污染不可变归档，弃。

### D3 provisional → 定稿两段发布

盘中微批次是 provisional 观察（带粒度/lag/freshness），不进发布契约的不可变产物通道；收盘对账一致后生成定稿产物，走既有幂等导入。备选：每次轮询发布不可变产物——产物爆炸且同日重复范围违反冻结语义，弃。定稿不一致显式失败保留双方证据。

### D4 模块边界

- `packages/data-core`：新增 `IntradayBarSchedulePolicy`（SchedulePolicy Port 实现）、会话时钟复用 `schedule_clock` + 交易日历；用量闸门扩展盘中预算核算。领域不依赖供应商。
- `adapters/mairui` / `adapters/data_mairui`：latest bar 方法与盘中发布窗口证据；HTTP 仅在此层（A3）。
- `apps/collector`：调度装配、freshness 按粒度参数化、盘中状态路由。
- `apps/web`：provisional/定稿/freshness 披露，桌面与移动。
- 应用侧导入路径不变：发布契约消费，换机仅改 `QTRADE_COLLECTOR_URL`/token。

### D5 预算与 pace

盘中预算 = 池规模 × 粒度窗口数/日（例：100 股 × 5m × 48 窗 ≈ 4800 请求/日；1m × 240 窗 = 24000，超默认日信用 10000）。超预算走既有 `UsageDenied` → deferred + 披露。pace 按实测档位独立配置，不改动历史 lane 的保守节奏；429 退避复用。

### D6 部署拓扑与传输安全

应用（2C4G 云）→ 采集（独立主机）：HTTPS + 服务 token，明文远程拒绝；采集 → MaiRui 仅出站。远程部署提供 Caddy TLS 覆盖示例与 runbook。主机选项：第二台小云 VM（推荐，7×24）；本机（仅盘中开机，缺口可补但家庭可靠性打折，freshness 告警兜底）；NAS 不推荐。跨机监控：应用侧采集健康轮询 + freshness 消费，离线显式披露。

### D7 可迁移操作化

迁移单元 = collector-db dump + archives 卷。新增导出/校验/迁移脚本：逐文件 sha256 清单、缺件拒绝、恢复后租约/计划幂等续跑。云盘/NAS 备份 = restic/rclone archives + 定期 pg_dump；恢复演练与换机复用同一流程，演练记录入验收。

### D8 探测先行

扩展 probe 脚本模式新增探测项：盘后（当日分钟覆盖、证书档位、全市场权限、1m Pro）与盘中（latest 语义、滞后测量，须交易时段执行）。证据脱敏、不可变样本；lag/pace 参数由证据冻结后才启用能力。

#### 盘后探测证据（2026-11-23，600519.SH，样本存 `.tools/data-probe`）

- `hsstock/latest/.../5/n?lt=5`：200，返回 5 根已收盘 5m bar，字段与 history 同形（含 pc），标签为区间末（14:40/14:45…），与既有 `bar_time` 口径一致。**5m latest 可作盘中轮询接口。**
- `hsstock/history/.../5/n` 当日 09:30–15:00：200，**48 根全session覆盖**（09:35 起），盘后已定稿；量额单位与既有转换校验一致。
- `hsstock/pro/latest/.../1/n`：**403**。配置开关 `COLLECTOR_MAIRUI_PRO_ENABLED=true` 不代表证书实际权限；**1m lane 阻塞**，试点粒度定为 5m，1m 待权限证据后另行启用。
- `hsrl/ssjy/all`：两次尝试（间隔 >60s）均 429 且无 Retry-After 头，**权限未验证，停止重试**；报价 lane 二期如需全市场，须先取得权限证据。`hsrl/ssjy_more`：200，快照字段可用（报价 lane 二期）。
- 限流响应头：各探测均无 rate-limit 头，**证书档位无 API 证据**，pace 提升前须在证书控制台确认档位；在此之前盘中 pace 取保守值。

#### 盘中探测证据（2026-11-24 下午盘，600519.SH，样本存 `.tools/data-probe`）

- `hsstock/latest/.../5/n` **返回当前未收盘 bar**（label 为区间末，超前墙钟）；策略的已收盘过滤（bar_end ≤ now − lag）按设计排除它。
- 跨 14:10:00 边界采样：14:05–14:10 bar 于 **14:10:17.1 首次出现 → 供应商已收盘 bar 滞后 ≈17.1s**；建议值 47s（+30s 余量），部署取整 **`COLLECTOR_INTRADAY_LAG_SECONDS=60`**，basis 指向 `intraday-lag-60bf3f9c19e1b128.json`。
- 5m bar 在周期结束后 ~17s 可用，盘中节奏按粒度周期轮询即可；证据文件 `intraday-lag-*.json`（4 次采样序列，含冷启动修正）。

## Risks / Trade-offs

- [latest 语义/滞后与文档不符] → 探测先行，证据前阻塞；定稿以 history 为权威兜底。
- [家庭网络承载采集漏轮询] → history 补缺 + freshness 告警；推荐 VM 主机。
- [盘中预算耗尽] → 显式 deferred + 披露；池规模×粒度配置指引；不静默。
- [证书档位低于假设] → pace 以实测为准，429 退避；不绕过限流。
- [迁移丢失任务状态] → 单元含 DB dump，校验拒绝部分迁移；恢复演练强制。
- [跨主机时钟漂移] → UTC 存储 + 显式时区（A11），runbook 要求 NTP。
- [provisional 被误用于实盘] → 发布契约拒绝冻结/导入 provisional（A10 边界）。

## Migration Plan

1. 选定采集主机，按 runbook 部署（TLS + token），应用侧配置地址。
2. 执行盘后探测 → 盘中探测，冻结 lag/pace 证据。
3. 试点池启用盘中 schedule（现有 enable/disable 控制），验证 freshness/告警/定稿/导入全链路。
4. 扩池并纳入预算治理；执行一次换机恢复演练。

回退：disable 盘中 schedule 即回到仅日线模式；归档与定稿产物保留，发布契约不受影响。

## Open Questions

- 报价 lane 的快照粒度与全市场权限利用方式（二期设计，不影响本变更规格）。
- ~~试点池默认规模与 5m/1m 默认粒度~~ 盘后证据已定：试点粒度 5m（1m Pro 403 阻塞）；池规模仍为运营配置。
- 第二台云 VM 的厂商与规格（运维决策，设计主机中立）。
- 证书限流档位（控制台确认前 pace 取保守值）。