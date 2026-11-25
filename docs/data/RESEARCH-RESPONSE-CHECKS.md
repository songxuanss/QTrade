# 研究数据响应检查

财务及公司行为的来源响应在解码或传输阶段失败时，独立采集模块保存 `ResearchResponseFailure`，与原转换检查、原始批次、发布质量分开。响应回执证明传输事实；检查记录证明一次响应被拒绝，均不代表当前任务状态、来源健康或数据已发布。

## 公开接口

```text
GET /v2/research/jobs/{request_id}/response-failures?limit=20&after_id={failure_id}
GET /api/v1/workspaces/{workspace}/data/collector/research/jobs/{request_id}/response-failures
```

后一条为QTrade会话桥接，分页参数相同。均需当前READ、真实作用域/任务关联，响应no-store。默认20、最多100项，以检查时间及稳定ID倒序keyset分页；无下一页时next_id=null。非法、其他任务或空间的游标拒绝，读取不创建检查、不下载、不触发重试。

返回 `ResearchResponseFailurePage`，包含scope_id、request_id、failures、next_id。每条独立v2检查包含failure_id、checker_version=`research-response-validation.v1`、stage=`response_validation`、status=`blocked`、封闭reason/error_code、failed_at，以及精确绑定的安全 `ResearchResponseReceipt` 元数据。normalized_record_count只能为null，不能把未知写成零。

| reason | 含义 | 错误与下一步 |
| --- | --- | --- |
| http_status_rejected | 完整响应的HTTP状态被来源Adapter拒绝 | 按授权、限流或不可用检查来源及配置，再显式重试失败任务 |
| provider_status_rejected | 完整响应的供应商业务状态拒绝或状态结构非法 | 原授权/限流/不可用语义保留；非法业务码按unverified处理 |
| invalid_json | 完整字节不能解码为有效JSON | unavailable；检查来源响应格式，恢复后重试 |
| payload_rejected | JSON已解码但获取页的结构校验拒绝 | unverified；核对来源结构及映射，不冒充转换或质量通过 |
| response_incomplete | 响应截断、总期限或大小上限触发 | timeout/unavailable；可保留零字节或有界前缀，不解码、不发布 |

转换发生在有效RAW页保存之后；该阶段的阻断仍走原 `/processing-failures` 和 `ResearchProcessingFailure`。旧端点、Schema及发布引用保持，响应检查不会混入旧列表。

## 持久化与恢复约束

获取窗口内先保存私有响应字节和回执，再确认回执已入库。来源调用返回或抛错后立即关闭回调窗口；只为最后实际拒绝的响应登记检查，不能把本次较早的成功响应误标为失败。没有收到响应不编造回执或检查；目录等无数据回执的失败仍由原任务错误说明。

登记前复核实际私有正文大小和SHA，随后0023追加的不可变检查表绑定原回执：外键及插入触发器核对完整回执JSON，应用再校验冻结计划、映射、分片与内容摘要。检查ID由回执及固定检查器、原因和错误码派生；幂等保存保留首次失败时间。新记录不含正文、URL、请求头或异常字符串；浏览器没有正文读取接口。

归档、回执索引或检查写入失败均不得继续转换或发布，不虚称“检查已保存”。已写原始证据保留，队列按原安全错误码结束；研究任务的显式重试及共享预算规则不改变。失败检查不提供HTTP字节离线修复：缺完整转换输入时仍须后续恢复能力，不能通过旧RAW重处理入口补造上下文或隐式重新访问供应商。

## 页面与部署

“财务与事件”的财务报表、分红与送转任务均提供“查看响应检查”。模态中按需分页，支持刷新、读取失败保留历史并重试、键盘和手机布局；旧任务无记录会明确提示不能据此认定质量通过。当前任务、转换检查、响应回执和发布结果分别可查看。

先部署包含0023迁移及契约的独立collector，再部署会话桥接与Web；保留原库、桶和身份。回滚不删除检查表或原始证据。验证与真实来源/fixture区别见[本轮验收](../testing/RESEARCH-RESPONSE-CHECKS-2026-10-21.md)。
