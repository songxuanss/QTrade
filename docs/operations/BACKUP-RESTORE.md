# 备份与恢复（OPS-05）

覆盖：应用库（qtrade）、独立 collector 库（collector）、行情库（qtrade_market）。
采集原始归档的迁移/校验另见 `scripts/collector-portability.py`（云盘备份/跨机迁移）。

## 工具

`scripts/backup-databases.py`：对每个目标库在容器内执行 `pg_dump --format=custom`，
拷贝到 `<output>/<UTC 时间戳>/<库名>.pgc`，并写 `manifest.json`（库名、字节数、sha256）。
清单不含任何凭证。

```bash
python3 scripts/backup-databases.py --output /var/backups/qtrade \
  --target app=qtrade-intraday-postgres-1:qtrade:qtrade \
  --target collector=qtrade-intraday-collector-collector-db-1:collector:collector \
  --target market=qtrade-intraday-market-db-1:qtrade_market:qtrade
```

建议每日定时（cron 或 systemd timer）执行，并异地/云盘留存：

```cron
17 3 * * * cd /home/pauls/Code/QTrade && .venv/bin/python scripts/backup-databases.py \
  --output /var/backups/qtrade --target app=... --target collector=... --target market=...
```

## 恢复

```bash
# 空库创建后，pg_restore 导入；账本与行数必须可核对
createdb -U postgres <target_db>
pg_restore -U postgres -d <target_db> --no-owner --no-privileges <库名>.pgc
psql -d <target_db> -c "SELECT count(*) FROM qtrade.schema_migration"   # 应用库
psql -d <target_db> -c "SELECT count(*) FROM qtrade_data.schema_migration"  # 数据/collector 库
psql -d <target_db> -c "SELECT count(*) FROM qtrade_market.market_bar"      # 行情库
```

行情库含 TimescaleDB 对象，恢复目标必须具备 timescale 扩展（用 timescaledb 镜像）。

## 演练记录（2026-12-07）

- 备份：`/tmp/opencode/backups/20261207T145655Z`（私有），三库 manifest 含 sha256；
  collector 1.70MB / app 0.39MB / market 43KB。
- 恢复：app 与 collector 入测试 PG 新库，market 入 timescale 容器新库。
- 校验：app secret_credential=2、qtrade.schema_migration=44、qtrade_data.schema_migration=26；
  collector schema_migration=26、intraday_freshness_snapshot=1；market market_bar=485、
  schema_migration=3。恢复后的迁移账本与业务行数一致，恢复可用。
