# 独立采集服务器远程部署与迁移 Runbook

适用：把采集栈（`compose.collector.yaml`）部署在与应用服务器不同的主机，避免应用服务器过载；采集数据可备份到 NAS/云盘，并可在负载过高时整体搬往高性能服务器。

## 1. 主机准备

- Ubuntu 24.04（项目交付环境），Docker Engine + Compose v2。
- **NTP 时钟同步必须启用**：租约、调度槽位与 freshness 全部依赖墙钟；跨主机时钟漂移会直接造成租约冲突或误判滞后。
- 出站网络可达 `api.mairuiapi.com`（443）。采集主机**不需要任何入站端口**给来源；入站仅 TLS 443（给应用服务器）。
- 磁盘：归档卷按采集范围规划，可在线扩容；归档是不可变原始批次，只增不改。

## 2. 部署（TLS + 服务 token）

```bash
# 强 token（≥32 字符），只存 .env，不入仓库/日志
openssl rand -hex 32   # → COLLECTOR_SERVICE_TOKEN

export COLLECTOR_DOMAIN=collector.example.com
docker compose -f compose.collector.yaml -f compose.collector.remote.yaml up -d
```

- `compose.collector.remote.yaml` 用 Caddy 终结 TLS（自动证书），collector 端口不再发布；`COLLECTOR_ALLOW_HTTP` 保持默认 `false`。
- 应用服务器侧配置：`QTRADE_COLLECTOR_URL=https://collector.example.com`、`COLLECTOR_SERVICE_TOKEN=<同一 token>`、`QTRADE_COLLECTOR_ALLOW_HTTP=false`。客户端对明文远程 URL 直接拒绝（`validate_endpoint`）。
- 盘中能力参数：`COLLECTOR_INTRADAY_LAG_SECONDS`/`COLLECTOR_INTRADAY_LAG_BASIS` 必须来自盘中实测证据（见 change `add-near-realtime-portable-collection` 任务 1.2），缺证据时盘中 lane 保持阻塞；`COLLECTOR_INTRADAY_INTERVAL_SECONDS` 为独立 pace，不得超过证书实测档位。

## 3. 验证

```bash
curl -fsS https://$COLLECTOR_DOMAIN/ready
docker compose -f compose.collector.yaml -f compose.collector.remote.yaml ps
```

应用侧：数据工作台 freshness 健康与导入状态链（采集完成/定稿/导入等待/导入失败/终端可见）；采集不可达时 API 返回 503 `unavailable`，UI 显式披露，不以缓存冒充最新。

## 4. 备份（NAS / 云盘）

迁移单元 = **任务库逻辑 dump + 不可变归档**，两者缺一不可：

```bash
.venv/bin/python scripts/collector-portability.py export \
  --archive-root /var/lib/docker/volumes/qtrade-collector_collector-archives/_data \
  --database-url postgresql://collector:<password>@127.0.0.1:5432/collector \
  --output /backup/collector-$(date +%F)
```

- 导出自带逐文件 sha256 清单（`manifest.json`）；凭证不入清单。
- 用 restic/rclone 把导出目录同步到 NAS 或云盘；定期 `verify` 子命令校验完整性。
- 建议频率：每日；归档增量大时先同步归档再导出任务库。

## 5. 换机 / 恢复（同一流程）

```bash
# 1) 旧机停写
docker compose -f compose.collector.yaml -f compose.collector.remote.yaml stop collector
# 2) 导出（若已有最新备份可跳过）
# 3) 新机准备空 collector 库与空归档目录，校验备份
.venv/bin/python scripts/collector-portability.py verify --input /backup/collector-<date>
# 4) 恢复：目标库必须为空（拒绝覆盖在线数据），归档目标必须为空
.venv/bin/python scripts/collector-portability.py migrate \
  --input /backup/collector-<date> \
  --archive-root <新机归档卷> \
  --database-url postgresql://collector:<password>@<新机>:5432/collector
# 5) 新机启动栈，应用侧改 QTRADE_COLLECTOR_URL 指向新机
```

- 恢复经 checksum-locked 迁移重建 schema 后按外键拓扑回填，序列位置一并恢复；租约/计划/覆盖状态续跑，产物不重复。
- 应用侧已导入数据与旧冻结引用不受影响（发布契约按产物身份幂等）。
- **演练要求**：每次变更备份策略或换机后执行一次恢复演练并记录结果（产物计数、计划状态、应用消费）。

## 6. 监控与故障

- 采集进程离线：应用侧 freshness/导入请求 503 披露；worker 日志 `collector ... temporarily unavailable`。
- 盘中滞后：按粒度 freshness 阈值（2×bar 周期+lag）触发告警事件 `collection.freshness.intraday.opened/recovered`。
- 定稿冲突：`intraday_finalization_conflict` 结构化日志 + `/v1/intraday/finalizations` 报告；不发布不一致产物。
- 来源限流/权限：探测证据与用量闸门显式披露，不静默重试绕过。

## 7. 边界

- 本 runbook 不授权实盘；采集主机不承载策略执行与交易。
- NAS 不建议承载采集服务本身（J4125/4GB 级别硬件不足以支撑持续采集+解析）；NAS 的角色是备份目标。
- 凭证仅存 `.env` 与部署密钥管理；日志、报告、截图、提交一律脱敏。

## 8. 单主机精简形态（资源受限主机）

`compose.single-host.yaml` 叠加在 `compose.yaml` 上，把容器数从 20+ 降到 ~9：

- **collector-db 共实例**：collector 任务库是主 postgres 实例上的独立 `collector` database（`infra/single-host/init-collector-db.sh` 初始化），不再单独起容器。仍是独立 database、不共享私有表，满足独立采集规格；分布式部署仍用 `compose.collector.yaml` 的专用 collector-db。
- **realtime 默认排除**：当前仅健康检查，`profiles: ["full"]` 门控；真实流式行情落地后再并入 api 进程。需要时 `docker compose --profile full up -d`。
- collector 走 bridge 内网 `http://collector:8100`，api/worker 经服务名访问。

```bash
docker compose -f compose.yaml -f compose.single-host.yaml up -d --build
```

配合每容器内存限额（见事故记录 INCIDENT-2026-11-24-OOM）与宿主 earlyoom，避免再次内存雪崩。