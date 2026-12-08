# Tasks: 回测扫描性能优化

- [x] create 拆共享上下文与按组合执行；扫描走共享路径（85 项回测测试全过）
- [x] worker 有界并发（默认 2，QTRADE_BACKTEST_CONCURRENCY 可调）+ 每 run 独立 engine/lease
- [x] 服务基准脚本 scripts/benchmark-sweep.py（真实策略与数据集）
- [x] 实测：服务路径 1.86×、批次墙钟 1.82s vs 2.94s；4 个有效运行全部完成且仅一次发布
- [x] 门禁：ruff、mypy 362 文件、openspec strict、宪法检查
