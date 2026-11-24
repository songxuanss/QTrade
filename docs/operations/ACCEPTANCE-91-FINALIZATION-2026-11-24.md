# 9.1 验收记录：收盘定稿→导入→终端可见（2026-11-24）

并行栈（qtrade-intraday，13001/18001/18101）部署态验证。

## 链路证据

1. **定稿报告**：`GET 18101/v1/intraday/finalizations` → 600519.SH 2026-11-24，publication 非空，matched=0，missing=48，conflicts=0，limitations=["盘中观察缺口 48 根，定稿以历史接口为准"]（今日盘后无盘中观察，history 定稿 + 缺口显式披露，符合设计）。
2. **投递**：`GET /v1/deliveries?consumer_id=qtrade-market` → 1（定稿产物注册入 collection_part 后可投递）。
3. **导入状态**：`collector_import` → `visible`（无错误码）。
4. **终端数据**：`qtrade_market.market_bar` 600519.SH 5m = **48 根**（今日全 session）。

## 过程中发现并修复的三个真实缺陷

1. **定稿循环缺 usage_scope**：scoped 用量操作 fail-closed → 每轮 deferred(unavailable)。修复：`_finalize_scoped` 包裹 actor/scope 上下文（main.py）。
2. **定稿产物未注册入库**：finalizer 只写归档文件，未 submit/complete part → 不进投递清单。修复：archive.publish 后 repository.submit + complete（intraday_finalization.py）。
3. **collector_import 状态约束缺新状态**：`pending`/`provisional` 被 CHECK 约束拒绝（代码改了没加迁移）。修复：迁移 0043 扩展状态集。

三者均有回归测试或部署态复验覆盖；17:11 的首次 deferred 另含主机重启后瞬时网络中断（history 端点复测 200/48）。

## 剩余

- **盘中 provisional 实时采集路径**（任务创建→盘中调度→非空 provisional 归档→freshness current/late→定稿 matched>0）待明日交易时段，已排自动化 09:45 执行。
- UI 终端可见的浏览器级复核随明日双视口脚本一并执行（今日证据为持久层 visible + 48 bars）。