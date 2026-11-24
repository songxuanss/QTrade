# 事故记录：2026-11-24 内存耗尽致整机假死

## 根因（多路证据交叉确认）

15GB 内存被 20+ 常驻容器（qtrade 两套栈、ta-* 六件套等，基线 ~57%）叠加 14:30 前后并发 Docker 构建（npm ci / uv sync）击穿；4GB swap 十分钟内填满后内核进入换页死循环：

- 16:10 最后采样：load 149.48（4 核）、167 任务 blocked、major fault 4509/s、CPU 43.76% system（页面回收）、内存 %commit 466%。
- 16:06:46 OOM 杀 ta-mongo（448MB 限额，failcnt 6487）——有限额的容器只死自己，无限制的全家桶拖垮整机。
- ~16:16 强制断电。强断电又导致 restart=no 的基础设施容器（minio 等）Exited(255)，api/worker（unless-stopped）连不上依赖进入崩溃重启循环烧 CPU。

**结论：不是单服务 CPU 高，是内存耗尽 → swap thrashing；CPU 大头是内核内存回收。**

## 已处置

1. 恢复两套栈全部服务（先起数据库/对象存储，再 api/worker/web），六入口 200。
2. 停止冗余崩溃循环的 `sso-app-1`（原生 SSO 3121 健康且为两栈共用；该容器绑 8000 冲突），`--restart=no`。
3. **intraday 栈全容器加内存限额**（docker update 即时生效 + compose 持久化）：api/worker 768m、web 512m、postgres 512m、market-db 1g、valkey 128m、object-store 256m、realtime 256m、collector 512m、collector-db 256m；runner 原有 768m。
4. 负载恢复 1.04，CPU 正常。

## 待办建议（需用户确认）

- **earlyoom**（未安装）：thrashing 前主动杀大户，防"整机假死只能断电"。安装属系统级变更，待确认。
- v1 栈与 ta-* 容器同样无内存限额（oom=0B），建议按同模式加限额。
- 构建错峰：避免服务满载时并发 npm ci / uv sync；或限制 buildkit 并发。
- 次要噪音：v2rayA snap 每秒尝试改 /etc/resolv.conf 被 AppArmor 拒绝，刷审计日志，建议检查配置。