# 多年度 K 线窗口与 URL 持久化部署验收（2026-11-23）

变更：`openspec/changes/add-multi-year-market-chart-ranges/`。
里程碑 1 `bcef428`（窗口/披露/十字光标/选股入口），里程碑 2（URL 持久化，本提交）。
本文档记录真实部署验收证据；不包含任何凭据、密码或带口令的连接串。

## 环境

- 部署链路（docs/testing/USER-VERIFICATION.md 既定拓扑）：Web `127.0.0.1:13000`
  （Next.js standalone 生产构建）→ API `127.0.0.1:3122` → SSO `127.0.0.1:3121`
  → 独立 collector `127.0.0.1:18100`；PostgreSQL / TimescaleDB `market-db` /
  Valkey / MinIO 来自本地 Compose 基础设施，数据卷持久。
- API/Worker 以只读挂载加载工作区源码；验收前重启两进程确认加载窗口规则
  （`MAX_CHART_DAYS=1827`）。Web 于两次里程碑后分别重建并重启容器。
- 实盘关闭（`QTRADE_LIVE_TRADING_ENABLED=false`）。
- 快照字体按 `apps/web/tests/snapshot-fonts.sha256` 校验 14/14 通过；因
  archive.ubuntu.com DNS 不可达，改从 mirrors.aliyun.com 下载同版本
  `fonts-liberation_2.1.5-3_all.deb` 与 `fonts-noto-cjk_20230817+repack1-3_all.deb`
  解包后逐文件 sha256 比对安装，字节锁定不依赖下载源。

## 门禁结果

| 门禁 | 结果 |
| --- | --- |
| 全量 pytest | exit 0，1435 passed / 299 skipped，无失败字符 |
| 定向 pytest `tests/test_workspace_access.py` | 29 passed（含窗口 200/400/422 边界） |
| `npm run check`（ESLint 0 警告 / Prettier / tsc / Vitest） | 21 文件 125 测试通过 |
| auth 全套（生产构建 + 锁定字体，Playwright） | 16 passed |
| `openspec validate add-multi-year-market-chart-ranges --strict` | valid |
| `openspec validate add-qtrade-phase1-mvp --strict`（协调后） | valid |
| `scripts/check_constitution.py` | passed |

## 真实部署 UI 矩阵（真实 SSO 登录，Playwright）

登录 `qtrade-integration@example.test`（密码取自本机 0600 私有文件，不入库）。

| 用例 | 结果 |
| --- | --- |
| 选股入口点击 601288 → 日线优先 | 打开「农业银行 · 601288.SH K 线图」，默认窗口「5 年」 |
| 日线覆盖披露 | 「查询窗口 5 年；实际已发布数据 2025/01/02 至 2026/11/16」 |
| 切换 1h | 默认「1 年」；披露 2026/01/05 09:30 至 2026/11/16 14:00 |
| URL 写入 | `instrument=601288.SH&granularity=1d&days=1827`；切 1h 后 `days=365` |
| 显式选「6 月」后刷新 | 图表自动恢复，周期 1h、窗口「6 月」，URL `days=180` 不变 |
| 非法深链 `granularity=1m&days=365` | 落到 1m 默认「1 日」，URL 重写为 `days=1`，无错误态 |
| 关闭图表 | URL 回到 `/workspace/market`，四个图表参数清除 |
| 会话过期（清 cookie）后深链返回 | 经 SSO 登录回跳 `?instrument=601288.SH&granularity=1h&days=180`，图表恢复 1h/「6 月」 |
| 手机视口 390×844 | 选股打开日线 5 年，`document.body.scrollWidth <= innerWidth` 成立，覆盖文本可见 |
| 1h 不可用态（auth fixture 503） | 显示「行情服务暂时不可用，请重试或稍后刷新」，不伪装空图表成功 |

截图存于验收机 `/tmp/opencode/qtrade-smoke2/`（登录后 QTrade 页面，无凭据）。

## 数据库覆盖交叉核对（market-db `qtrade_market.market_bar`）

- `601288.SH / 1d`：最早 2025-01-01 16:00 UTC（北京 2025-01-02），最晚
  2026-11-15 16:00 UTC（北京 2026-11-16）；跨多个增量数据集合并去重后 452 根
  Bar 与 UI 一致。**不足 5 年**，UI 按实际覆盖披露，未宣称完整五年。
- `601288.SH / 1h`：2026-01-05 01:30 UTC 至 2026-11-16 06:00 UTC，与 UI
  北京时间披露一致。

## 拒绝与边界路径

- API 层：分钟线 365 天 / 小时线 366 天 → 400 `invalid chart query`；
  日线 1828 天 → 422（HTTP 宽松上限）；权限拒绝路径保持（pytest）。
- BFF 层：`workspaceMarketChart` 与后端同白名单，非法窗口不到达 API。
- 图表查询经 BFF server action 服务端转发，浏览器侧无法直接审计 API 请求；
  窗口有效性由客户端 `resolveChartDays` + BFF 白名单 + API 校验三层保证，
  分别由 Vitest、auth 深链用例与 pytest 覆盖。

## 已知限制与后续项

- 601288 日线回填至 5 年属于数据采集 Goal 的下载/发布链路，不在本变更范围；
  回填后复测 5 年窗口实际覆盖（tasks「后续项」）。
- 日线长间隔（春节/国庆）目前以对冲文案披露并链接数据质量页；接入交易日历
  区分长假与真缺口为后续规格细化。
- auth fixture 的 1h 503 与 MOCK 数据仅证明 UI 拒绝/空态行为，不构成供应商
  真实接入证据；真实来源闭环以 market-db 已发布数据与采集 Goal 台账为准。