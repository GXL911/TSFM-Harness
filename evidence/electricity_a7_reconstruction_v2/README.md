# A7 DE-LU 完整基线参考：reconstruction v2

本轮保留原 A7 协议，重新实现缺失的执行与诊断路径，并从原始文件进行了两次完整复验：每次 **2,835/2,835 cells computed，0 失败**。两次计划、完整 ledger 和 summary 逐字节相同。交付时源码摘要与执行版本 `5fe329c3ce4a42a5ff4430380a07ef44611cdce7` 一致；最终 station 状态由 [current_status](../../docs/current_status.md) 和 PR CI 决定。

## 复核入口

```bash
python scripts/freeze_de_lu_benchmark_protocol.py --check
python scripts/run_de_lu_baseline_benchmark.py --verify evidence/electricity_a7_reconstruction_v2/benchmark.tar.gz
```

只需核心依赖，不加载 checkpoint，也不需要外部原始文件。重放校验文件成员／摘要、规范化 A5 表内容、协议、完整分母，重编译所有请求／真值／job，验证 canonical 预测载荷，独立计算逐例评分与全部汇总。

| 文件 | 保存事实 |
| --- | --- |
| `benchmark.tar.gz` | 第一轮完整 ledger、计划、精确规范化表、freeze、协议、执行环境、汇总和文件 manifest |
| [summary.json](summary.json) | 全部分母与 66 个聚合，包括充分统计量 |
| [protocol.json](protocol.json) / [freeze.json](freeze.json) | 原 A7 协议与原 A5 身份绑定 |
| [verification.json](verification.json) | 两次原始准备／执行相等证明、第二轮环境与完整汇总、原始摘要 |
| [compact manifest](../../data_manifests/electricity/de_lu/baseline_benchmark_reconstruction_v2.json) | 新 v2 参考证据索引，不覆盖历史 v1 |

## 实际范围

协议来自 `a7-clean-materialization@bb0c15989d4d2e673ad03a3116717c4c19740fd3`，摘要仍为 `3413dc77eebb46a441740dad09494122eb1521fd3a1c4d711013a4c6c9899cb8`。A5 freeze 为 `01b02cc80f53530c848645e751607b6910d9b01e3e2a8c6e5abb8cfc52e473b8`。625 个小时交付日、320 个季度小时交付日，各三条基线；目标 MTUs 为 14,999／30,720。

历史长度按原生行数为 336／1,344；预测一个 Europe/Berlin 交付日，保留 H60 的 23／24／25 与 M15 的 92／96／100 步。日／周季节基线采用固定原生步数 24／168 或 96／672，不宣称逐钟点 DST 对齐。窗口不跨频率分区。

| 基线 | 物理时长加权 MAE（EUR/MWh） | 物理时长加权 RMSE（EUR/MWh） |
| --- | ---: | ---: |
| daily seasonal naive | 27.6686 | 44.0167 |
| last value | 34.0162 | 53.4239 |
| weekly seasonal naive | 33.2092 | 53.3773 |

汇总同时保留分区 native micro、交付日 macro、DST slices、跨分区物理分钟加权 micro。RMSE 汇总平方误差后开根号；原生 M15 行不会被当作四倍物理时长。全部数值由逐例充分统计量重建，不依赖旧 staging 汇总。

## 原始文件复现与身份边界

原始文件不在本归档分发。持有原始两份 CSV 时，可依 [实施文档](../../docs/research_round_a7_seoul.md) 在两个新目录各自执行 `--raw-paths ... --output ...`，第二次增加 `--compare FIRST_DIRECTORY`。每次准备都重新生成 A5，并要求与已提交 freeze 完全一致。仅归档重放不能替代这个原始文件准备步骤；本轮已经分别完成两次。

原候选的诊断模块和完整 v1 ledger 未恢复，因此这里是明确命名的新 **reconstruction v2**；不声称逐字节复现旧 ledger。新的 canonical ledger 摘要是 `03ac33805577ceab902853ab808eaafcf620e9cb549359dd83b55e1ceb7f5642`。两次 v2 相等与旧 v1 是否相等是不同问题。

此路径是有界的基线参考执行，复用 canonical request、adapter session、预测载荷和 evaluator；没有 durable events 或 study 续跑承诺。失败会保留在原分母，严格接纳只允许全部 computed。归档重放验证保存的预测和评分，不重新调用基线；第二次完整原始准备和执行另证实复现一致。它不等于训练基线、真实基础模型电价研究、ENTSO-E 接入或广义 G4 验收。
