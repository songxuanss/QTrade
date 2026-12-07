# 设计：闭市新鲜度判定

## 算法

`_expected_session_close(checked_at)` 在亚洲/上海时区下，从今天向前最多回退 15 天：

1. 命中会话且 `open <= now < close`：返回 None（会话内，纯阈值逻辑）。
2. 否则取该日所有 `close <= now` 的收盘点最大值并返回。
3. 当日尚未开盘（无收盘点）则继续回退；休市日（`sessions()` 为空）直接跳过。
4. oracle 抛错或 15 天无结果：返回 None，回退纯阈值。

`observe()` 状态优先级：`unknown`（无 bar）→ `current`（年龄 ≤ 阈值）→
`closed`（非会话时段且 `last_end >= expected_close`）→ `late`。

- 收盘后：expected_close = 当日最后收盘点；最后一根 bar 已归档即 closed。
- 午休：expected_close = 上午收盘点；上午 bar 齐即 closed。
- 次日开盘前/周末/假日：expected_close = 最近交易日收盘点。
- 闭市但最后 bar 缺失：不满足 closed 条件，回退阈值后仍 late（正确告警）。
- 日历不可用：永不进入 closed，保持阈值告警。

## 契约与告警

- `status` Literal 增加 `closed`；快照既有「current 必须年龄 ≤ 阈值」不变量自然保持：
  closed/late 均要求超龄，新鲜永远优先 current。
- recovered notice 的终态集合由 `{current}` 扩为 `{current, closed}`：收盘即事件解除。
- 打开中的 late episode 在 closed 时关闭一次；之后闭市时段不再开新 episode。

## 边界

- 假日准确性依赖交易日历数据；日历元数据不可用时退化为阈值告警（披露，不静默）。
- 该变更只影响新鲜度评估与告警，不影响采集调度、定稿与发布语义。

## 配套：收盘尾窗与降级层

- **收盘尾窗（必要前提）**：原调度在收盘即跳过，导致当日最后一根 bar（收盘时刻才闭合、
  供应商滞后后才可见）永远采不到，`closed` 无法达成。调度策略现在允许最后会话
  close+lag 内的最后一次派发；尾窗之后恢复跳过。定稿器仍是最终兜底。
- **freshness 循环降级**：日历元数据失败原会让整个评估循环每轮抛错 deferred。循环现在
  捕获会话查询异常并以本地自然日为覆盖窗口继续评估；闭市判定的日历失败回退在 runner
  内独立生效，两层都不让元数据故障关闭新鲜度本身。
