# 研究质量v2与完整分片验收（2026-10-22）

本轮修复v1门禁只遍历“已经存在的分片”、遗漏整个冻结分片时可能继续发布的缺口。默认新发布使用research-quality.v2，与离线重处理共享独立research_pages完整分片/游标链校验；增加身份及采集时钟检查。v1显式复现分支与旧引用保持。完整4.1–4.4和Goal仍未完成，不由本项推导全部类别质量或恢复就绪。

## 部署

真实入口13000、认证API3122、独立collector18100及原PG/归档/Worker；保留原身份、库、桶，项目内restart恢复原生三进程。无新迁移，全部23项迁移摘要复核一致。最终Web镜像 `sha256:50a08ffd96850bed7fb65d127583ff6b9c86d3c2dd36b7ce4064fa262b1eab98`；collector镜像 `sha256:f3d56119d82737a5b7cf2e5930278262d0b78e491d2a144e70e989919439c6b8`。

接口及语义见[质量历史说明](../data/RESEARCH-QUALITY-HISTORY.md)。新增只读分页不读取来源，不写检查。每页至多100份摘要，每份至多64种完整合并原因；不截尾，次数是检查项而非记录数。旧Schema不改写。

## 核心与持久化

定向对照证明同一不完整产物在显式v1下warning、新默认v2下blocked，原始及标准仍保存。补齐第二分片明确的0行空页后，仍只有原一条标准记录，生成新的完整产物并通过原有研究警告门禁，没有伪造第二证券数据。

隔离PG验证发布拒绝后没有publication，阻断质量已持久保存；随后补齐输入、发布新产物，原阻断产物及检查保留。当前任务历史分页同时包含blocked/warning，非法游标及外部空间拒绝。9个生产模块mypy通过；115项分组隔离回归通过，随后14项发布/契约/桥接定向复验通过（有重叠，不累加为独立总量）。其中覆盖重处理、发布、原有研究响应与旧生命周期；摘要测试验证1000次重复原因无损合并、错误计数/状态拒绝及65种原因明确超限。

## 受控场景的部署UI

专用预算验证空间准备两份明确fixture任务：一个当前阻断、一个先阻断后补齐空分片并发布。后者保留21个实际门禁拒绝的产物/检查，加一次修复发布，共22项，用于20+2分页。使用真实归档、PG、标准转换和发布服务，未调用供应商、未伪称UI创建或生产Worker下载。所有曾被阻断的产物没有publication，新修复产物仅1条记录及两个原始分片（行数1、0）。

初版fixture构造器把类上的验证source覆盖为MaiRui实例source；这些原始证据保留在专用空间且能力evidence仍为fixture，未改写或删除。修正生成器在构造后显式设置`verification.research.quality.v2`，另存原证据，再准备正确标记的对照任务并复验；UI脚本增加API列表来源精确断言。任务详情不含request字段，首次该断言出现TypeError，改从实际列表契约读取，未削弱来源断言、未重下真实数据。最终报告每次开始先清除passed状态、记录阶段及原任务ID，不用旧通过报告掩盖失败。

最终UI脚本为 `apps/web/tests/verification-research-quality-ui.mjs --live-references`，真实SSO管理员/采集READ、1440/390、两fixture共8组合；验证阻断原因、22项分页、键盘打开/展开/Escape、读取失败保留历史后恢复、刷新后同一记录、受阻消费者无公开引用、角色/跨空间/匿名/非法游标拒绝、axe0和无横向溢出。最终8个fixture组合及4个真实发布读取，共12项通过；私有 `review/research-quality-v2-ui.json` 的passed=true且记录原request_id。最终READ手机阻断模态人工复核，原因、警告、版本及分页完整无裁切；中间报告不代表完成。

## 真实来源及旧引用

最终部署上新UI提交财务6个披露版本和公司行为28条，均经真实SSO/API/PG/生产Worker/MaiRui/非空HTTP和RAW/新v2质量warning/发布/消费者/刷新，桌面手机axe0、无溢出。原31条事件版本另行保留核对；当前28条快照差异不认证历史完整、PIT或因子准确性。

私有报告为 `review/research-quality-v2-financial-ui-results.json`、`review/research-quality-v2-distribution-ui-results.json`。真实质量模态及API读取另覆盖两角色、两类别，共4项；warning不被显示为阻断或完整研究就绪。

只读证明命令：

```sh
.venv/bin/python scripts/verification-research-quality-archive.py
QTRADE_RESEARCH_REPORT_PREFIX=research-quality-v2- .venv/bin/python scripts/verification-research-response-archive.py
```

两项通过：所有fixture原始/标准保留、阻断产物无发布、补齐后的空页与1条记录精确核验；新真实发布按v2复现全部质量，旧真实财务发布按v1复现质量，摘要及content_version保持。来源精确HTTP字节/SHA→RAW→发布关系另行证明。不把受控数据、queued或旧图表当成本轮真实来源成功。

## 尚未完成

当前RAW离线入口仍要求完整输入；HTTP-only解码恢复、异常分页的完整诊断、行情/因子规则、完整类别严重性和调度/用量/新鲜度/隔离恢复均需继续。不勾选4.1–4.4，整体19/43。项目完成后的沪深北一年全量A股日线按Goal第8节、任务9.7执行，尚未运行；本轮样本不替代它。
