# 研究数据响应检查验收（2026-10-21）

本轮补齐财务及公司行为获取阶段的版本化拒绝检查、持久化、公开分页和实际UI，不修改原RAW转换检查或发布引用。覆盖HTTP/业务状态、非JSON、页结构拒绝及不完整传输；详细接口与操作见[接口说明](../data/RESEARCH-RESPONSE-CHECKS.md)。完整质量4.1–4.4及整体Goal仍未完成，19/43不变。

## 部署与原始证据

入口仍为 `http://127.0.0.1:13000/workspace/data`，SSO3121、认证API3122、独立collector18100及原持久Worker。原身份、数据库和对象保留，原生三进程通过项目内受控restart刷新；未prepare或cleanup。Web最终镜像 `sha256:67b077f09c899fc4bae71886f76de319cee0fe0abc7226bc9cb0c12d5975d466`；collector最终镜像 `sha256:691814d5bb51a2b40e015c8a2127b386bac051ede88e0a2b67d554df97d86b9a`。

0023只追加独立不可变检查表、索引及回执绑定触发器；旧22项迁移不改写。5个修改的collector生产模块通过安装模块路径逐项SHA核对，与最终工作树匹配。只读私有证明脚本在最终collector上复核全部23项迁移摘要、四份故障任务及精确响应大小/SHA、回执/检查集合相等、未知标准数量、无RAW/标准/发布，通过。

## 受控故障的真实页面验证

`verification-research-response-fixture.py --report-prefix response-checks-`及同前缀的`--partial`产生四份终止任务：财务401共21份独立获取回执、公司行为200非JSON一份、财务超时非空前缀一份、公司行为不完整零字节响应一份。使用实际获取Adapter、归档与PG，传输为受控Mock/异常，无真实供应商调用，非UI创建或生产Worker领取。21次是受控Executor直接调用，不声称真实执行了21轮生产重试。新前缀保留此前故障证据，不覆盖旧任务。

`verification-research-response-checks-ui.mjs`通过真实SSO、会话桥接及collector查询，分别用管理员/采集READ角色、1440/390视口核验四份任务，共16个组合。验证内容：

- 严格v2和no-store、原作用域/任务/回执、封闭原因、未知标准数量及无发布；旧转换列表为空，不混入新检查。
- 21条分为20+1页，键盘进入、翻页、展开及Escape关闭；刷新回到同一不可变记录。
- 管理与READ手机均受控中断读取，保留旧记录并提示，再恢复正常查询；不触发来源或重新创建任务。
- 非法页长/游标、错误任务、匿名、跨空间和正文路径拒绝；axe0、无横向溢出。最终手机模态截图人工复核，原因、操作、版本和分页未裁切。

首次实际UI暴露公司行为面板遗漏入口：接口及财务页正常，但公司行为页没有“查看响应检查”。修复该面板接入并重建Web，沿用原四份任务复验16组合通过，没有重造夹具替代。首次失败日志、检查报告及安全截图另存；这是本轮UI发现并修复的缺陷。

核心后续收紧获取窗口：来源调用结束即关闭归档回调，保存检查期间 retained callback 被拒绝；19项定向契约测试通过，最终collector重建后继续真实成功回归。归档核验、最终公开读取与页面复验针对最终版本执行；没有把旧镜像结果当成最终来源执行证明。

## 真实来源成功回归

在最终collector上分别通过UI新建两份下载：财务2015报告期6个版本、600519.SH公司行为28条；均为真实SSO/API/PG/生产Worker/MaiRui/非空响应和RAW/质量warning/发布/消费者浏览/刷新。两视口axe0及无溢出；公司行为旧31条冻结版本另行保留并核验，当前来源28条差异沿用[此前调查](COLLECTION-RESPONSE-VALIDATION-2026-10-21.md)，不推导历史完整或PIT。

私有报告 `review/research-response-checks-financial-ui-results.json`、`review/research-response-checks-distribution-ui-results.json` 记录本轮新任务与发布身份。精确响应/RAW/发布核验命令：

```sh
QTRADE_RESEARCH_REPORT_PREFIX=research-response-checks- .venv/bin/python scripts/verification-research-response-archive.py
.venv/bin/python scripts/verification-research-response-checks-archive.py
```

最终 `--live-references` 页面复验另核对两角色对本轮成功发布的空响应检查列表、明确“不能据此认定质量通过”及原发布身份；空列表不产生虚假失败，也不替代实际质量。最终16个故障组合及4个真实发布读取，共20项通过；私有 `review/research-response-checks-ui.json` 中passed=true，不把中间观察记录当完成。

## 自动验证与限制

`scripts/selftest-research-acquisition.py`使用分别拥有的可销毁PG库执行7组：47、13、11、7、5、12、5项，共100项通过。含实际本地TCP截断/只有头/响应前断开/超限/滴流超时、套件重开、分页、首次时间保留、触发器拒绝修改/删除/清空及伪造回执；本地TCP不等于真实供应商故障。初轮桥接测试的模拟Remote未分发新增路径，补齐模拟后全组通过，未放松生产校验。后续窗口收紧的19项定向测试与此重叠，不累加为独立总量。

6个生产Python模块mypy通过；修改Python Ruff、Web TypeScript及ESLint/Prettier、OpenSpec严格检查通过。新增两份v2 Schema，旧Schema及发布摘要无改动。测试有既有Starlette/httpx弃用提示，无失败。

本轮不是HTTP-only离线修复或全部类别门禁交付；行情/因子获取阶段仍需完整异常矩阵，研究异常分页的独立安全诊断也须继续核对。自动计划、全类别新鲜度、用量、公平性和隔离灾备等原任务仍保留未完成。用户追加的一年全量沪深北A股日线在原项目验收完成后执行，当前未执行，不能由本轮两份样本或旧1/5/20池替代。
