# Collector 迁移演练记录（2026-11-24）

部署态演练：从运行中的并行 collector（qtrade-intraday-collector，18101）导出，校验后迁移到全新空库。

## 步骤与结果

1. **导出**（容器内，真实运行库 + 归档卷）：
   `python /tmp/collector-portability.py export --archive-root /data/archives --database-url "$DATA_COLLECTION_DATABASE_URL" --output /tmp/collector-export`
   → `{"exported": true, "file_count": 1}`（当日无采集，归档为空；dump 含全部任务/计划/覆盖状态）。
2. **校验**（主机）：`verify --input ...` → `{"complete": true, "missing": [], "mismatched": []}`。
3. **迁移**（全新空库 collector_drill_target + 空归档目录）：
   `migrate --input ... --archive-root <空目录> --database-url <空库>` → `{"migrated": true}`。
4. **状态核对**：目标库 `collection_schedule` 3 行，名称与启停状态与源库一致（2 个 disabled 验证计划 + 1 个 enabled 定稿验证计划）。

## 结论

- 迁移单元（任务库逻辑 dump + 归档）在部署态完整可用；checksum 清单校验通过；空目标围栏生效。
- 归档为空时 file_count=1 属预期；有采集数据时归档逐文件 sha256 一并校验（见 tests/test_collector_portability.py 篡改/缺件用例）。
- 云盘/NAS 备份与换机高性能服务器复用同一 export→verify→migrate 流程（runbook 第 4/5 节）。

## 边界

- 演练目标库为一次性临时库，演练后丢弃；未触碰任何运行中服务。
- 凭证不入本记录；导出清单不含凭证。