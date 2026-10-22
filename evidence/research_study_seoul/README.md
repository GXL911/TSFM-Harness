# Seoul Bike：首项非能源真实 study

本归档使用执行前冻结的配置，完成 **196/196 formal cells**，以及 **56/56 pilot cells**。模型为固定权重的真实 Chronos2 CPU 推理，另有 last-value、日季节和周季节基线。执行源码为 `5fe329c3ce4a42a5ff4430380a07ef44611cdce7`；完整源码摘要、包版本、route、事件、预测和评分在归档内。

## 如何复核

安装核心包后，在仓库根目录执行；重放不需要模型、网络或外部 CSV：

```bash
python scripts/verify_forecast_study_bundle.py evidence/research_study_seoul/study.tar.gz
python scripts/verify_forecast_study_bundle.py evidence/research_study_seoul/pilot.tar.gz
python scripts/verify_forecast_study_bundle.py evidence/research_study_seoul/initial_cache_failure.tar.gz
```

`verification.json` 记录交付时的严格源码核验。后续合法源码维护后，默认重放仍可进行；`--verify-source` 则要求当前源码字节与执行时完全一致。

| 入口 | 内容 |
| --- | --- |
| [report.md](report.md) / [report.json](report.json) | 从逐例证据重建的完整指标、配对差、失败分母与执行成本 |
| [summary.json](summary.json) | 精简分数、四季块配对差及研究边界 |
| [admission.json](admission.json) | 原始摘要、时间粒度、缺失／重复检查和输入准入 |
| [preregistration.json](preregistration.json) | 同时冻结的 pilot／formal 身份与案例数 |
| [environment.json](environment.json) | 实际包版本、CPU 环境、checkpoint 修订与权重摘要 |
| [initial_cache_failure.json](initial_cache_failure.json) | 首次缓存环境失败及修正记录 |
| `study.tar.gz` / `pilot.tar.gz` | 原始数据、冻结计划、逐例预测、durable events、评分与报告 |
| `initial_cache_failure.tar.gz` | 首次失败尝试，完整保留 24 成功／32 失败 |

## 固定问题与数据

数据来自 [UCI Seoul Bike Sharing Demand](https://archive.ics.uci.edu/dataset/560/seoul+bike+sharing+demand)，DOI `10.24432/C5F62R`，CC-BY-4.0。8,760 个连续小时、无缺失和重复时间；295 个零需求／非运营小时全部保留。日期加 Hour 转为 Asia/Seoul，这是明确的研究解释，原 CSV 没有时区字段。只准入目标历史与确定性日历；未来天气、运营状态和原始 Holiday 列不准入。

执行前同时固定 pilot 为 2018 年 1／4／7／10 月各 15–16 日，formal 为同月份各 15–21 日。两者分别 8／28 个 origin，pilot 是 formal 的子集，不能相加为 36 个独立样本。没有依据 pilot 分数挑选日期、模型或表示。每例历史 168 小时，预测 24 小时，不请求分位数，真实模型点输出为 q0.5 median。

| 条件 | 合法输入 | formal MAE | formal micro RMSE |
| --- | --- | ---: | ---: |
| T / last value | 目标历史 | 422.6235 | 550.0988 |
| T / daily seasonal | 目标历史，周期 24 | 152.6607 | 308.6091 |
| T / weekly seasonal | 目标历史，周期 168 | 255.3438 | 479.4222 |
| T / Chronos2 | 目标历史 | **85.4020** | **164.2725** |
| H / Chronos2 | 目标与历史 cyclic 日历 | 101.2287 | 196.3493 |
| F / Chronos2 | 与 H 相同历史，加未来 cyclic 日历 | 110.7230 | 228.6897 |
| O / Chronos2 | 目标、历史及未来 one-hot 日历 | 103.3295 | 194.7718 |

MAE 单位为每小时租车数量；micro RMSE 从所有平方误差汇总后开根号，不能与平均逐日 RMSE 混用。每日窗口长度相同，所以 MAE micro 与逐日 macro 数值相同（仅可能有浮点末位差）。

H→F 的平均逐日 MAE 增加 9.4942，约 **9.38%**；11 天改善、17 天恶化。四个季节块的 MAE 差分别为 1 月 +1.7085、4 月 +21.4043、7 月 +15.3763、10 月 −0.5121，方向并不完全一致。F→O 总体 MAE 降低 7.3935，但改善集中于 7 月（−33.4530），其余三个块略恶化；而且这个对照同时改变历史与未来表示，不能归因为纯未来信息效应。

## 失败与结论边界

首次 pilot 的 24 条基线成功、32 条 Chronos2 请求因遗留 `TRANSFORMERS_CACHE` 指向旧目录而失败。该尝试没有真实 Chronos2 预测；失败是环境问题。统一 task-local 缓存路径后，在新目录执行完全相同 frozen fingerprint，得到 56/56；formal 的计划没有因失败或 pilot 分数改变。

这是同一个真实模型跨能源与城市需求场景的研究闭环，**并非第二模型验收**。结果不支持“加入日历必然更准”；也不能从四个季节块推导普遍机制、统计显著性、官方数据集排行榜或未知预训练暴露下的独立泛化。重放证明保存的输入、身份、预测载荷、事件和评分一致；不重新执行 checkpoint。
