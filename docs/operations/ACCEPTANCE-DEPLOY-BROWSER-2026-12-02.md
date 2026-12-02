# 部署 + 浏览器实测验收（2026-12-02）

用户指令：助手自行部署项目，并通过浏览器实测功能与 UI。

## 部署背景

- 主机重启后并行栈 web 容器（13001）退出未恢复（无重启策略）；api/worker 镜像落后于
  `0d793114` / `9a13836d` / `8ccf1070` 三个修复提交。
- 处置：从当前 main（`fca01e0d`）重建应用栈与独立 collector 栈；`compose.yaml` 为数据服务
  与 web 补齐 `restart: unless-stopped`，x-python 构建加 `network: host`。
- 运行时配置（OIDC 并行客户端、collector lag=60s 证据闸门等 42 项）从运行态容器提取并
  逐项核对零差异后注入重建；凭证不入库、不入日志（浏览器填密码经仅回环临时服务注入，
  用毕即停）。
- v1 基线栈（13000/3122/18100）与共享 SSO（3121）不受影响。

## 部署过程问题与修复

1. **bridge 无出口导致构建失败**：本机 Docker bridge 网络无 DNS/出口（与
   `compose.collector.local.yaml` 注释一致）。应用栈 `Dockerfile.python` 的
   `uv sync` 在 revision LABEL 变化后缓存失效重跑，bridge DNS 失败。修复：
   `compose.yaml` x-python 构建加 `network: host`（与 collector 构建同模式）。
2. **旧镜像 migrate fail-closed**：11-24 旧 api 镜像迁移集早于库 schema，
   `MigrationError: database migration is newer than this application` 拒绝执行
   （设计行为）。必须从当前树重建镜像，不能用旧镜像绕过。
3. **collector authorizer 变量名漂移**：local 覆盖用 `COLLECTOR_LOCAL_AUTHORIZER_URL`
   做 substitution，提取运行态 `COLLECTOR_AUTHORIZER_URL` 不生效，重建后一度指向
   v1 基线 3122。已补正确变量名重建，恢复 18001；全量 env 比对仅剩一项死配置
   （`COLLECTOR_MAIRUI_FACTOR_HISTORY_READY_MINUTES`，当前代码不读取）。
4. **web 无重启策略**：主机重启后 13001 持续 down 的根因；本次补齐。

## 部署结果

- 应用栈 `qtrade-intraday`：api/worker/web/realtime 镜像 revision `fca01e0d`；
  migrate exit=0；`18001/ready` 200、`13001/` 200、`13001/health` 200；全容器 healthy。
- collector 栈 `qtrade-intraday-collector`：当前树重建，`18101/ready` 200，
  lag=60s（basis 证据文件引用保持）、authorizer=18001。
- 实测时段含 A 股下午盘（13:00–15:00），盘中链路为活体验证。

## 浏览器实测矩阵

入口：http://127.0.0.1:13001（本树并行栈，Chrome 实机 + browse 扩展）。

| # | 流程 | 结果 | 证据 |
| --- | --- | --- | --- |
| 1 | 登录/权限：OIDC 登录、授权确认、会话；未登录重定向登录页 | 真实通过 | 统一登录→授权确认（parallel 客户端）→/workspace/data；初始未登录访问被重定向 3121 |
| 2 | 数据工作台四视图（目录/下载/任务/来源）加载 | 真实通过 | 四 tab 渲染、范围栏、最近任务 20 条 |
| 3 | 一键采集全链路：UI 预览→提交→worker→供应商→非空原始批次→可见完成 | 真实通过 | 任务 69c20ae7（14:22:48）→ part 5b70078f completed（payload 790B）→ 归档 22 个新文件（payload 2.6–5.5KB + receipt）→ market_bar 1d 5 行（11-25/26/27/30、12-01；今日未收盘正确排除）→ UI「采集完成 · 5 条标准记录 · 5 条原始记录 · 归档 SHA-256 · 终端可见」 |
| 4 | 盘中实时链路（活体）：计划启用→provisional 导入→freshness 收敛 | 真实通过 | 计划 a8e10c49 14:20 启用；part 14:20/14:40/14:45 完成；collector_import provisional 链（14:20:17/14:40:06/14:45:03）；freshness late(10:05 bar)→current(14:15→14:40 bar)，阈值 660s 含 lag 60s |
| 5 | 盘中监控面板桌面+移动、刷新持久 | 真实通过 | 桌面截图（计划卡「已启用·下一运行槽 14:25」+面板 current）；移动 390×844 面板 current·14:40 bar；任务深链 `collector_job=` 刷新后选中与完成状态恢复 |
| 6 | 拒绝/门控路径 | 部分通过 | 草稿版本提交回测被 403 门控拒绝（「版本尚未通过静态校验…」）；顶栏「实盘已关闭」+ 交易执行「实盘安全门控」披露、无运行时前置（回测+审批）；无 lag 证据拒绝沿用既有测试证据（本轮 collector 带证据，未重复 live 拒绝） |
| 7 | 策略版本：模板→不可变 v1→静态/参数校验→生命周期 | 真实通过 | v1 保存（code sha 18c3fb95422c）；静态校验 429 节点；参数校验 draft→validated 14:30:49；**回测提交未通过，见缺陷 F1** |
| 8 | 告警闭环：late 警告→recovered 提示→认领→确认 | 真实通过 | 事件流 10:06:35Z 警告 + 14:21:08Z 恢复（episode 23682fde，lag 60）；处置历史「认领 14:25:45」「确认 14:26:00」 |
| 9 | 市场终端：已发布数据进图表 | 真实通过 | 600519.SH 1d K 线 5 根 Bar（2026-11-25→12-01）、均线/周期切换；「实时数据源未配置」明确披露 |
| 10 | 移动端无横向溢出 | 真实通过 | scrollWidth 341 ≤ innerWidth 355；tab 条局部滚动 |
| 11 | 可迁移工具复验（重建后） | 真实通过 | 容器内 export 989 文件 → verify complete=true、missing=[]、mismatched=[]；manifest 留存 /tmp/opencode/portability-manifest-2026-12-02.json（私有） |

## 缺陷与外部限制（不记为通过）

- **F1（未解决缺陷）**：回测实验 UI 提交返回 400，UI 仅显示通用「请检查回测区间、资金和
  输入参数」。已排除：区间与数据集边界完全一致（11-24T16:00Z→12-02T16:00Z）、schema
  边界满足、执行模型键与取值通过 `BacktestExecutionModel.from_config`、参数 resolve
  纯校验通过、生命周期已 validated。API 日志仅 trace 无错误体，BFF 丢弃 400 详情，
  浏览器侧无法取得 server action 载荷（text/plain 不被网络捕获返回）。根因待载荷级
  取证；回测/报告流程本轮**未通过**，不计入完成。
- **F2（外部预存）**：MaiRui metadata 刷新循环 403 unauthorized；运行 5 天未改动的 v1
  collector 同样存在（30 分钟 29 次），属供应商侧/证书元数据权限问题；行情采集不受
  影响。旧计划「9.1 定稿链路验证」因此 paused 并在 UI 披露原因（修复后重新启用）。
- **F3（设计边界）**：盘中 cadence 创建仅 collector API（UI 自动更新表单为每日/每周/
  季度首日）；UI 负责盘中监控。与 PARALLEL-VERIFICATION 一致，非缺陷。

## 边界

- 两栈 `QTRADE_LIVE_TRADING_ENABLED=false`，不接实盘。
- 定稿对账（17:10 后）沿用 2026-11-25 部署态验收（matched=47/conflicts=0），本轮不重复等待。
- 截图/报告/提交不含凭证；临时凭证服务已停止，浏览器标签已关闭。
- 盘中实测计划 a8e10c49 保持启用（会话感知、信用上限 500/日），可在 UI 停用。