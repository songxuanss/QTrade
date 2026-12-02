# 数据采集与展示区重构 · 设计方案

依据：web-design-guidelines（结构/可用性准则）+ frontend-design（视觉识别）+ 主流量化终端调研（覆盖矩阵为主视图、一键订阅、配置折叠）。

## 审计结论（web-design-guidelines）

机械反模式已基本合规（无 `transition:all`、无裸 `outline:none`、按钮用语义 `<button>`、aria-label 已覆盖、表单有 label）。**待改进点集中在结构与少数细节：**

- 结构：15 个 tab、遗留"兼容采集任务/逐笔与兼容"入口、同一数据三视角（数据集/原始批次/质量）重复。
- `apps/web/src/features/data/intraday-panel.tsx`：日期用 `toLocaleString` → 建议 `Intl.DateTimeFormat` 显式时区（guideline: i18n）。
- 表格数字列未统一 `font-variant-numeric: tabular-nums`（guideline: typography）。
- 空态/加载态文案可更明确（guideline: content-handling，空态是行动邀请而非空白）。

## 设计 token（frontend-design）

**主题定位**：专业量化研究终端——克制、数据密度优先、可读性第一；不做花哨营销感。

- Color（深色，避开"近黑+酸绿"模板）：底 `#0F141B`、面板 `#161D27`、分隔 `#243040`、正文 `#DCE4EE`、次文本 `#8DA0B8`、主强调 `#5B9BD5`（冷静蓝，非酸绿）、正向 `#4CBB7C`、警示 `#D9A441`、负向 `#E0645C`。
- Type：单一无衬线族（系统 CJK 栈）承担界面；数据/数字用等宽并 `tabular-nums`；标题 `text-wrap: balance`；数字列右对齐。
- Layout：左"范围与订阅" + 右"覆盖矩阵"主区；配置全部右抽屉；不逐 section 做滑入动画（仅页首一次 reveal），尊重 `prefers-reduced-motion`。
- Principles：① 范围→订阅→覆盖一屏；② 覆盖矩阵是结果主视图（不是任务列表）；③ 配置默认折叠；④ 质量/新鲜度是数据内联属性非独立 tab；⑤ 空态给下一步动作。

## 线框

```
┌────────────────────────────────────────────────────────┐
│ 股票池[沪深300▾] [代码…]      ⚡采集全部   高级配置▾      │
├───────────────────────────────┬────────────────────────┤
│ 覆盖矩阵（池×类别，色=新鲜度） │ 配置抽屉（实时/数据集） │
│  池A  ▓100 ▓96 ▓92 ▓100 ▓100  │  ·盘中持续采集[开关]    │
│  池B  ▓100 ▓83 ▓64 ▓100 ▓100  │  ·粒度/定稿/freshness   │
│  池C  ▓100 ▓100 ▓41 ▓100 ▓100 │  ·复权/留存/来源优先级  │
├───────────────────────────────┴────────────────────────┤
│ 进行中（仅 running/recent，紧凑，非全量任务表）          │
└────────────────────────────────────────────────────────┘
```

## 与旧结构映射

- 顶层 4 → 3：数据目录+多维下载 → 采集；研究数据集+原始批次+质量 → 数据集与质量；新鲜度+用量+来源能力+自动更新 → 来源与计划。
- 删：兼容采集任务、逐笔与兼容（遗留，功能入主流程，旧深链参数保留别名）。
- 质量：独立 tab → 数据集内联标记列。

## 实施与验证

1. 分支上重构采集区组件（新 IA + token）。
2. `Intl.DateTimeFormat` 替换日期格式化；数字列 `tabular-nums`。
3. web check（lint/format/typecheck/vitest）+ 受影响 Playwright 快照在 Ubuntu 24 字体环境再生成。
4. 保留 `data_view`/`monitor_view` 旧参数别名重定向。

## 实施记录

- 阶段 1（已提交）：`5d05cd68` Intl 日期 + tabular-nums；`10a82d61` 删遗留兼容 tab（深链别名保留）。
- 阶段 2（2026-12-02，表格与布局清晰度）：行情表改报价网格形态（有界滚动 + sticky 表头 +
  行 hover + 排序方向指示 + 表头焦点环）；采集范围栏 desktop sticky（mobile 保持底部固定栏）；
  结果表行 hover；涨跌幅/字节数改 `Intl.NumberFormat`；报价时间显式 Asia/Shanghai；
  加载态补 …；搜索 placeholder 给示例；strategy 输入 `:focus` 升级 `:focus-visible`。
  验证：web check 全绿（129 vitest）、auth e2e 16/16、baseline e2e 7/7 零回归；
  仅 `data-results-{desktop,mobile}` 快照因阶段 1 删 tab 的预期差异在锁定字体环境再生成；
  browse 实机目验行情表与 sticky 范围栏（scroll 900 时 bar top=8）。
- 阶段 3（待实施）：顶层 4→3 IA 合并、覆盖矩阵主视图、配置抽屉、质量内联列；
  遗留 minor：图表 tooltip/缺口时长 toFixed、自选移除 undo、>50 列表虚拟化。