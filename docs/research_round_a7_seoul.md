# A7 与首项非能源研究：实施顺序和验收

本轮从 main 的入口整理后继续。先完成现有材料能够支撑的两个闭环：A7 领域基线参考实验、Seoul Bike 非能源真实模型研究。第二原生模型、ENTSO-E 和研究入口续跑各有独立准入条件，不能用代码存在替代实际验收。

## 1. A7：保留原协议，独立重建执行证据

协议来自 `a7-clean-materialization@bb0c15989d4d2e673ad03a3116717c4c19740fd3`，原协议摘要保持为 `3413dc77eebb46a441740dad09494122eb1521fd3a1c4d711013a4c6c9899cb8`。原候选诊断模块和完整 ledger 未找回，因此本轮执行明确为 **reconstruction v2**，不宣称旧 v1 ledger 逐字节复现，不用旧汇总倒推实现。

原材料仍是 A5 两份精确 SMARD CSV；prepare 重新生成原 A5 manifest，必须完全相同才继续。协议预先枚举 625 个小时交付日、320 个季度小时交付日，以及三条基线，共 2,835 cells。历史长度是原生行数：336／1,344；日／周季节基线采用固定原生步数，不冒充本地钟点匹配。

```bash
python scripts/freeze_de_lu_benchmark_protocol.py --check
python scripts/run_de_lu_baseline_benchmark.py --raw-paths /path/to/first.csv /path/to/second.csv --output .artifacts/a7-first --prepare-only
python scripts/run_de_lu_baseline_benchmark.py --execute-prepared .artifacts/a7-first --archive .artifacts/a7-first.tar.gz
python scripts/run_de_lu_baseline_benchmark.py --verify .artifacts/a7-first.tar.gz
```

第二次完整运行使用新目录和相同原始文件，再加 `--compare .artifacts/a7-first`。两次规范 ledger 和 summary 必须相同。`--verify-source` 另核对执行源码字节，合法维护后默认语义重放仍可进行。

执行目录保留规范化 A5 表、完整冻结计划、每例 canonical 预测、评分记录、失败与汇总。规范化表用精确浮点表示留存；重放先对原 A5 内容摘要核验，再重编译请求与真值、验证 job／预测摘要、独立评分。重放不加载模型，也不需要外部原始文件。原始文件→A5 的复验是独立的 prepare 验收步骤；归档重放不能替代它。

`ElectricityDayAheadCompiler` 拥有独立数据副本，一次完整核验后编译多个日子；普通日、DST 短日与长日分别与 one-shot 参考比较。物理 horizon 不填充、不裁切。评分复用 canonical evaluator；聚合分别报告分区 native micro、交付日 macro、DST slices、物理分钟加权 micro。RMSE 先汇总平方误差再开根号。

本参考路径不声称提供 durable events 或中断恢复。失败保留在完整矩阵，严格接纳要求全部 computed。源代码、两次完整执行、归档重放、篡改／失败保护、CI 共同通过后才更新 A7 状态。

## 2. Seoul：先固定问题，再查看真实结果

数据为 [UCI Seoul Bike Sharing Demand](https://archive.ics.uci.edu/dataset/560/seoul+bike+sharing+demand)，DOI `10.24432/C5F62R`，CC-BY-4.0。ZIP／CSV 摘要固定在已有 inventory；本轮重新取得并核对。准入代码在 `diagnostics/seoul_bike_study.py`，复用现有 source conversion，不另造转换语义。

```bash
python scripts/prepare_seoul_bike_study.py --csv /path/to/SeoulBikeData.csv --output .artifacts/seoul
tsfm-study --execute-prepared .artifacts/seoul/pilot --threads 2
tsfm-study --execute-prepared .artifacts/seoul/formal --threads 2
tsfm-study --verify .artifacts/seoul/formal
tsfm-study --inspect .artifacts/seoul/formal
```

实际 checkpoint 为 `amazon/chronos-2@29ec3766d36d6f73f0696f85560a422f50e8498c`，权重摘要 `ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42`。执行环境与版本单独记录；缓存存在不等于推理已经完成。

| 条件 | 模型合法输入 | 能回答的问题 |
| --- | --- | --- |
| T | 168 小时目标历史 | 目标历史参考 |
| H | 目标与历史 cyclic 日历 | 历史表示引入的影响 |
| F | 与 H 完全相同的历史，加未来 cyclic 日历 | 同历史下未来日历的影响 |
| O | 目标历史与历史／未来 one-hot 日历 | 表示方式对照，不能称为纯未来信息效应 |

所有条件 H=24、quantiles=[]，主指标 MAE／RMSE。三基线仅参与 T。周季节基线点预测可用恰好一周历史；请求残差分位点时仍要求额外历史行。

在查看模型结果之前同时固定 pilot（2018-01/04/07/10 各月 15、16 日，56 cells）和 formal（同四个月 15–21 日，196 cells）。原配置及两个 frozen fingerprint 在 `data_manifests/research/seoul_bike_protocol_v1.json` 登记。pilot 的八天包含于 formal 的 28 天，不能叠加成 36 个独立窗口；formal 不依据 pilot 分数选日期、表示或模型，也没有“必须变准”门槛。

全部零需求和非运营小时保留；Asia/Seoul 是明确研究解释，原 CSV 没有时区字段。未来天气、运营状态和原始 Holiday 列不准入；只用由时间确定的日历。预训练暴露未知，四个季节块只作描述性比较，不能推导广泛机制或统计显著性。

交付需要原始摘要与质量检查、两份预先冻结计划、真实逐例预测、配对差、完整失败分母、环境和权重记录、独立 archive/replay。负结果同样保留。

## 3. 后续三个工作包如何继续

| 工作包 | 第一步 | 验收后才扩大什么 |
| --- | --- | --- |
| 第二丰富请求模型 | 固定上游代码／权重、一个真实请求，与官方调用对照；用现有 route 描述与 contract_v2 | 先 ETT 小矩阵，再复用 Seoul 的相同窗口；不凭家族宣称升级能力 |
| ENTSO-E | 复用独立采集包，先确认认证、DE_LU／FR 两区与固定月份的 native UTC 数据、摘要和覆盖 | 先价格＋确定性日历；有 cutoff 前版本证据后再接负荷／风光预测，最后扩区 |
| study 续跑 | 冻结“不可改变分母、身份和已提交预测”的恢复合同，故障注入后重启 | 先单进程中断恢复；失败重试须显式新 attempt，不能覆盖旧失败或复用不匹配计划 |

第二模型候选需重新核验当前官方接口与许可，不机械升级旧 `timesfm` route。未来敏感性和换序结果按 `contract_v2` 记录为观察，隐藏值与输出轴仍是硬检验。ENTSO-E 当前最新回填不自动等于历史 cutoff 已知版本。续跑必须区分 forecast 已提交、评分未保存、cell 已保存和完整报告已封存四种中断位置；直到故障注入验收通过，现有 `run_study` 仍只执行一次。

## 4. 本轮实际交付

执行源码在查看本轮模型结果前固定为 `5fe329c3ce4a42a5ff4430380a07ef44611cdce7`。两份 Seoul 配置、准入规则、窗口与 A7 实现同在该提交；之后追加证据、回归验证与状态文档，没有按结果调整日期、模型或信息条件。

| 闭环 | 实际结果 | 复核入口 |
| --- | --- | --- |
| A7 v2 | 两次独立原始准备；各 2,835 computed；完整 ledger／summary 字节一致 | [A7 证据与重放](../evidence/electricity_a7_reconstruction_v2/README.md) |
| Seoul pilot | 同一冻结身份先 24 成功／32 缓存失败，修正环境后新目录 56/56 | [失败原因与完整归档](../evidence/research_study_seoul/initial_cache_failure.json) |
| Seoul formal | 196/196；H→F MAE +9.38%，28 天中 17 天恶化 | [报告与研究边界](../evidence/research_study_seoul/README.md) |

A7 用的是三条经典基线；Seoul 真实模型仍是 Chronos2。两项完成都不会自动关闭第二模型、ENTSO-E 或断点恢复。A7 最终 station 状态以 [current_status](current_status.md) 和实际 CI 为准。

[本轮验收 CI](https://github.com/GXL911/TSFM-Harness/actions/runs/39723005748) 已通过 Python 3.10／3.11／3.12 与 Windows，覆盖新旧归档重放、源码单测、validators、Ruff 和仓库外 wheel 使用；据此将 A7 更新为 CLOSED / GREEN（reconstruction v2）。最终报告副本的换行曾被打包整理误改，字节一致性测试发现后恢复了归档原件并重新通过验收；没有改变预测或评分。

## 5. 下一批如何开工和停止

本表的第二模型工作现已由 [TimesFM3 真实闭环](timesfm3_native_research.md)完成对应范围：官方对照、ETT 小矩阵与独立机制、相同 Seoul 窗口和归档重放。下面保留原工作顺序与合同；study 恢复已经实现并增加进程中断验收；ENTSO-E 已在平台恢复后完成两区 SDAC 真实下载、准入和 140/140 案例研究；原 599 暂缓和 mixed-auction 拒绝材料仍保留。不是再次重构已经完成的 route 接入。

建议先做第二模型最小真实请求，再做 study 恢复合同，最后在认证与 vintage 条件允许时接 ENTSO-E。三者分开验收，不把它们塞进一次未经限界的大重构。

**第二模型**先交付一页能力表：固定上游代码／权重／许可，逐项列出输入轴、point 定义、分位点顺序、历史／未来协变量、mask 与多系列能力。TimesFM 当前官方版本只是待审候选，旧 route 的存在不能替代该表。先用 1 个 target-only 与 1 个合法丰富请求对照官方调用；官方接口不能表达的条件必须拒绝或明确换研究问题，不能丢弃输入继续执行。通过后预先固定 ETT 的 8 个 origin 与两个合法条件（最多 16 个模型 cells），加 7 个独立机制请求；再扩展到 Seoul 已保存的相同窗口，避免同时换数据、窗口、表示和模型。输出是 native adapter、上游差分、失败分母、权重／环境与可重放证据。精度恶化不是实现失败；非法输入被静默接受才是停止条件。

**study 恢复**先冻结原目录的不可变身份和恢复状态机。启动时核验保留数据、frozen 计划与已有预测；源码逐文件摘要按本轮用户要求改为 `--record-source` 可选记录，已提交预测不得重新推理；评分缺失只能从已提交预测继续。四种故障点分别是预测提交后、评分持久化前、cell 保存后、报告封存前；每一种都要自动中断／重启，并比较无中断参考的 job、预测字节、metric、最终分母与报告。失败重试必须显式新 attempt，保留原失败事实；两个进程同时写入须拒绝。验收后才把 `--resume` 暴露给使用者，之前仍只执行一次。

**ENTSO-E**复用已经拆出的独立采集包，先确认可用认证；不把当前环境未发现 token 写成“用户没有 token”。先固定 DE_LU／FR、UTC 区间和官方查询参数，两区各一个连续月份，保存响应原文、摘要、下载时间、native 分辨率、重复／缺口／跨日与 DST 检查；小时聚合作为独立派生表，不能覆盖 15 分钟源表。先研究历史价格与确定性日历。对负荷／风光预测，若没有 cutoff 之前可获得版本的证据，则停止该协变量分支，不能用今天回填的历史值替代。当两区真实闭环可重放后再扩展到 38 区；采集测试通过不等于 38 区数据已下载或研究已完成。

当前实现与验收以 [study 恢复合同](study_resume.md)、[两区入口](entsoe_two_zone.md) 和 [current_status](current_status.md) 为准；上述表保留最初工作包的规划背景。

2026-10-23 的 [ENTSO-E 实物与重放](../evidence/research_study_entsoe/README.md)完成了本表限定的两区价格＋确定性日历闭环。38 区覆盖、发布时点 vintage、负荷／风光与 auction-cutoff 研究仍不在完成声明中。
