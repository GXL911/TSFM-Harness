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

本轮的执行结果与最终验收状态将随对应 evidence 和 current_status 更新；本文件本身不是完成证明。
