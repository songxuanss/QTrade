# 行情与因子响应拒绝检查

本接口记录一次来源响应被拒绝的历史事实，不代表任务当前仍失败，不替代发布质量判断。HTTP回执不是有效RAW行或标准记录，HTTP200也不能证明采集成功。

- 原`GET /v1/jobs/{job}/parts/{part}/processing-failures`继续只返回v1转换阻断记录。
- 新`GET /v2/jobs/{job}/parts/{part}/response-failures`返回v2 `CollectionResponseFailure`；业务会话桥接为`GET /api/v1/workspaces/{workspace}/data/collector/jobs/{job}/parts/{part}/response-failures`。
- 两种查询均要求当前READ及真实scope/job/part关联；新查询no-store，不提供正文、URL、请求头、租约或任意归档路径。没有记录不能推导检查通过。
- 新记录包含schema_version=2、failure_id、scope/job/part、attempt、checker_version、mapping_version、stage=response_validation、封闭reason/error_code、status=blocked、normalized_record_count=null、HTTP回执ID和failed_at。Schema见`packages/data-contracts/schemas/v2/CollectionResponseFailure.schema.json`。
- reason为http_status_rejected、provider_status_rejected或invalid_json。保持原unauthorized/rate_limited/unavailable任务错误及重试策略；布尔、字符串和结构化业务code不能伪装合法整数成功码，按unverified结构错误阻断，不额外消耗自动重试信用。未知标准数量不能填0。

Provider在HTTP字节归档回调成功后发出安全ResponseRejected。Worker核验当前HTTP回执并保存独立不可变检查；登记失败按可恢复存储错误处理，不声称已有可查询记录。无本次HTTP回执的目录请求失败不编造数据回执。已截断/超时传输继续沿用原有不完整证据，不能借此新检查伪装成完整响应。

归档写入核验scope/job/part/actor/source/attempt/lease/映射与UUID派生身份，流式校验私有封套SHA；单回执元数据64KiB、响应封套96MiB、引用响应合计256MiB。引用正文不复制到诊断。相同检查再次保存保留首个失败时刻；旧v1检查、发布清单和冻结研究引用不改写。

UI在“查看质量报告”中按时间合并两类安全历史，显示明确原因和对应操作：授权问题核对证书/订阅；限流或不可用先查看当前任务是否已安排重试，终止后再重试失败部分。标准数量保持未知，历史记录不替代当前任务/质量/发布状态。

这不是HTTP解码离线修复接口：只有HTTP字节而缺少完整转换检查点时仍不能使用现有离线重处理，需要继续实现冻结获取上下文及受控解码恢复。完整4.1–4.4及全Goal以验收台账为准。
