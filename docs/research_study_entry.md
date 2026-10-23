# 可配置研究入口：固定任务、执行、报告和重放

第一次使用先读[完整主线导读](understand_project.md)。安装后可直接运行
`tsfm-study --demo --output .artifacts/demo`，无需自备 CSV。用
`tsfm-study --explain .artifacts/demo/config.json` 查看窗口、信息条件和 route 拒绝理由，
用 `tsfm-study --inspect .artifacts/demo/study` 查看经过重放核验的逐例预测和失败。
两个查看命令都支持 `--format json`，不会向 study 写入文件；prepare-only 也输出可读计划。

本入口复用现有 DatasetSpec、ForecastTaskSpec、ForecastRequestPlan、模型 session、durable execution、MetricRecord 和 benchmark completeness。它将两个已有专用研究工作流中的常见操作组合为 CSV + JSON 配置；模型适配与评分语义仍由原有核心负责。

维护者修改入口前可先阅读[维护边界与兼容性检查](study_maintenance.md)。

## 用户需要提供什么

| 配置 | 内容与边界 |
| --- | --- |
| sources | CSV 路径、时间列、频率；可选 SHA256、URL、revision、系列 ID 和日历派生。未提供摘要时计算摘要并固定到 frozen.json。 |
| cases | 目标、历史/未来协变量、静态特征、context、horizon、quantiles、显式 origin。origin 是第一条待预测行的零基索引。 |
| availability | 可选完整 FeatureAvailabilityRule 列表；发布滞后进入现有 mask materializer。未来目标不进入模型请求。 |
| models | 注册模型名称、实际模型 ID、adapter 参数和参与的 cases。不同案例自动复用同一路由的 session。 |
| metrics | 现有 MetricSpec 名称或 `{name, version, params}`。optional_metrics 明确允许缺席的指标；未计算结果继续保存。 |
| comparisons | 两个 case/model 端点；必须预测相同来源、目标、series/origin、horizon 和真值。require_same_history 额外核对历史、mask 和静态值。 |
| max_cells | 窗口物化前检查的最大精度案例数；包含不兼容请求。隐式 panel 的精确系列数需先解码来源。 |
| probes / max_probe_cells | 可选独立机制套件及显式预算；每套七个推理请求，不进入精度评分分母。 |
| step_group_size | 按预测步分组 MAE、RMSE、偏差；多目标分别报告。 |

未知字段、重复 ID/模型路由、错误摘要、错序或不连续时间网格、越界窗口、角色或 availability 不一致、错误配对会在编译阶段拒绝。编译不创建模型。原始 CSV 不静默排序或填补；当前 window materializer 要求窗口内原始动态值有限，再应用发布滞后 mask。面板 ID 按 CSV 字符串保留，例如 `001` 不会变成 `1`；每个系列独立生成请求，不代表联合多系列模型能力。

日历派生只依赖时间戳：`calendar` 可包含 `hour`、`weekday`（sin/cos）和 `hour_one_hot`、`weekday_one_hot`（24/7 列）。派生过程不拟合真值，列名冲突会拒绝；所用组件列表进入数据修订身份。

转换配方 `source.conversion` 可声明 `encoding`、`rename_columns`、`timestamp_format`、`hour_column`、`timezone`。例如日期列加独立小时列：

```json
{"encoding":"latin-1", "rename_columns":{"Date":"date"}, "timestamp_format":"%d/%m/%Y", "hour_column":"Hour", "timezone":"Asia/Seoul"}
```

小时必须是 0–23 整数，日期必须在午夜；时区转换要求原始时间无时区，DST 歧义/不存在时间拒绝。不会自动补值或丢弃零需求。配方进入数据修订身份；未声明 conversion 的历史配置保持原数据身份。当前只验证了显式配方的人工回归数据，这不是首尔真实数据研究接纳。

## 一个仅需核心依赖的例子

准备自己的 `data.csv`，至少包含 40 条连续小时数据和 `date,target` 两列。使用 [minimal.json](../examples/studies/minimal.json)：

```bash
python -m pip install .
tsfm-study \
  --config examples/studies/minimal.json --data-root /path/to/my-data \
  --output .artifacts/my-first-study
tsfm-study --verify .artifacts/my-first-study
```

例子使用 last_value、seasonal_naive 和空分位点集合。WQL 保留为 not_applicable，配置将它声明为 optional，不会把概率输出伪装成已存在。若请求分位点，经典基线提供的是历史残差经验分位点，报告保留其原生 uncertainty_source，不能解释为模型原生分布。

Python 入口对应如下：

```python
from tsfm_lab.study import prepare_study, run_study, verify_study

prepare_study(config_path, output_dir, data_root=data_root)
summary = run_study(output_dir)
replayed = verify_study(output_dir)
assert replayed == summary
```

## 先固定计划，再推理

`--prepare-only` 保存精确原始 CSV 和全部编译身份。研究者可以在推理前审阅 frozen.json、任务、请求摘要、模型修订、信息条件、配对和分母：

```bash
python scripts/run_forecast_study.py --config examples/studies/ett_information_v1.json \
  --data-root /path/to/ett --output .artifacts/my-ett-study --prepare-only
python scripts/run_forecast_study.py --execute-prepared .artifacts/my-ett-study \
  --threads 2 --source-commit <published-source-commit>
```

配置和数据固定后再运行。`--source-commit` 是发布源码的审计指针，不能替代本地代码核验；run.json 默认保存 Git 指针、Python 和实际后端版本；源码逐文件 SHA256 仅在启动时显式使用 `--record-source` 才记录。`source_layout` 区分 checkout 与安装包：checkout 额外记录可用脚本、pyproject、CPU lock、本地 commit 和 dirty 状态；安装包只记录实际保留的包源码，不要求仓库文件存在，也不声称已验证后端锁定环境。

`tsfm-study` 与 `python -m tsfm_lab.study.cli` 均可在安装后使用。checkout 中的 `scripts/run_forecast_study.py` 保留为同一 CLI 的兼容入口。配置和数据文件由用户提供，不随 wheel 分发。

prepare 要求输出目录为空。首次运行使用 `--execute-prepared`，中断后使用 `--resume <原目录>`；已提交预测不会重新推理，评分和报告可继续，记录过的失败不自动重试。写入受跨进程锁保护。详见 [断点恢复合同](study_resume.md)。

## 结果保留什么

| 文件/目录 | 可复核内容 |
| --- | --- |
| submitted_config.json / frozen.json | 原始用户配置、固定后的实际配置、数据/任务/请求/计划摘要、全部预期案例 |
| inputs/ | 精确原始 CSV；真值和未来完整数据位于研究存储中，不传给 provider |
| runtime/ | 合法请求、执行事件、原生 canonical forecast artifact；实际模型、点源、分位点、后端元数据 |
| evaluation/ | 独立评分真值、MetricRecord 和 EvaluationEvidence |
| benchmark/ / experiments/ | 原有计划、完整实验分母、执行与必需指标完整性检查 |
| cells/ | 每个计划案例的 evaluated、execution_failed 或 score_failed 结果与错误 |
| report.json / report.md | 两种汇总口径、逐窗口配对、按预测步和目标分组误差、概率输出说明、冷/热调用成本、失败清单 |
| probes/<probe_id>/ | 独立冻结计划、请求/事件/预测、七项结果和重放机制报告；不保存精度真值或指标。 |
| manifest.json | 整个结果目录的文件成员和 SHA256；修改、删除或新增文件都会被发现 |

冷调用成本包括 adapter/checkpoint 加载；热调用成本是 provider 执行时间。评分和持久化不计入这些调用成本，completion.json 单独记录整个执行阶段 wall time。评分失败时已提交的预测和推理成本继续保留；执行失败没有成功预测耗时，报告中保留其失败分母。时间值绑定真实 durable events。

`micro` 合并兼容 MetricRecord 的充分统计量，再执行归约；`macro` 平均逐窗口指标。RMSE 这两者一般不同，WQL 也可能不同。不同来源、任务、模型和指标不合并；多目标评分沿用内部 scorer 定义，多目标 RMSE 与 FEV 的归约差异仍存在。scalar_count 是测量数量，不是独立统计样本数。报告不给时间依赖窗口伪造独立样本置信区间或显著性结论。

报告中的 completeness 是执行/必需指标自动检查，不是维护者对模型能力或项目阶段的人工接纳。

## 独立重放与归档

重放使用保留的原始 CSV 重新编译合法窗口，再逐项核对固定计划、TaskSpec、全部请求/真值身份、durable events、模型路由、原始预测字节、评分记录、实验分母和报告。Chronos2 原生请求额外核对合法后端输入摘要及实际 checkpoint 修订。无需加载模型或联网。

```bash
python scripts/run_forecast_study.py --verify .artifacts/my-ett-study --verify-source
python scripts/archive_forecast_study.py .artifacts/my-ett-study study.tar.gz
python scripts/verify_forecast_study_bundle.py study.tar.gz --verify-source
```

`--verify-source` 适用于启动时选用了 `--record-source` 的运行或已有历史源码记录，要求当前执行源码集合与记录完全一致；版本或安装布局变化后，应恢复记录的执行版本和布局再核验。默认核验仍检查数据、事件、预测、评分和报告，但不把当前源码和过去源码宣称为同一版本。archive 使用固定元数据，拒绝链接、重复路径和路径穿越。未来数据也包含在可移交数据包里，因此数据包需遵循源数据自身的分享权限。

## 通过统一入口运行机制探针

使用 [ett_mechanism_probes_v1.json](../examples/studies/ett_mechanism_probes_v1.json)，保持已有固定 ETTh1 快照和 Chronos2 revision：

```bash
tsfm-study --config examples/studies/ett_mechanism_probes_v1.json \
  --data-root /path/to/ett --output .artifacts/my-mechanism-study --prepare-only
tsfm-study --execute-prepared .artifacts/my-mechanism-study --threads 2
tsfm-study --verify .artifacts/my-mechanism-study
```

该配置只有 1 个真实精度案例与 7 个独立机制案例，作用是迁移验收。探针检验未来输入敏感性、隐藏值不变性、空分位轴及两个目标的列顺序；不证明更多信息改善误差、静态特征消费或联合多系列能力。失败探针和失败检验保留完整分母，CLI 返回非零状态。

旧 ETT 专用 writer 已退役；历史 v1 audit 仍通过 `scripts/run_chronos2_native_study.py --verify <audit.json>` 或完整 bundle verifier 重放。复现旧 writer 必须使用归档记录的历史提交。

## 官方 FEV Task 对照的限定范围

可选 [compare_fev_study.py](../scripts/compare_fev_study.py) 会将保留的 CSV 转为本地 Parquet，通过真实 `fev.Task` 的窗口 materialization、`get_input_data`、`get_ground_truth` 和 `evaluation_summary`，与保存的请求和预测逐项对照。

当前限定：单系列、单目标、规则间隔 origins、无发布滞后/静态特征，所有预测均已提交且评分。对照 MAE/RMSE/WQL，**比较官方 summary 与内部 window-macro**。多目标、lag、缺失值、其他指标和官方 benchmark 数据总体均未据此声明兼容。

```bash
python scripts/compare_fev_study.py .artifacts/my-ett-study --output .artifacts/my-ett-fev.json
python scripts/verify_forecast_study_bundle.py study.tar.gz --official-fev
```

官方依赖可使用已有 [CPU 锁定环境](../constraints/chronos2_native_cpu.txt)。FEV 0.10.0 要求正数 num_proc；datasets 4.4.1 即使 1 也启动多进程。`study/fev_compat.py` 在任何数据预处理前要求上述两个精确版本，未知版本给出明确拒绝。对照器限于同步执行，仅在加载预处理期间，用局部 Dataset.map 包装将 num_proc 改为 None，串行执行相同上游 callback。窗口构造和评分代码保持原样；证据明确记录这个执行设置。检查输入时读取 Arrow 原始值，避免 Hugging Face numpy 展示格式引入 float32 转换；官方 scorer 本身也直接读取 Arrow 表。

这是一项使用官方软件的协议差分，仍不是官方 FEV benchmark 子集验收，也不关闭 G4/A7。

## 本次真实验证的固定设计

[ett_information_v1.json](../examples/studies/ett_information_v1.json) 在推理前固定：ETTh1/ETTh2 两份摘要锁定 CSV，8 origins，context=168、horizon=24，固定 Chronos2 revision。7 种信息/输出条件 × 2 来源 × 8 窗口 = 112 次 Chronos2；两个 target-only 基线各 16 次，共 144 个案例。保持全部配对和失败分母。

两个问题预先写在配置中：同历史下开放未来日历是否改善误差；循环/独热表示是否产生不同误差。ETTh1 既有结果已被观察过，它是复跑；ETTh2 与之同领域同来源。独热表示使日历变量从 4 增至 31，不能单独识别编码机制的因果效应。预训练重合未知，不调参、不选择 checkpoint、不做显著性声明。

获取配置中锁定的数据：

```bash
python scripts/download_study_sources.py examples/studies/ett_information_v1.json --data-root .artifacts/ett-data
```

Chronos2 安装与固定 checkpoint 下载见 [已有真实闭环文档](chronos2_native_closure.md)。本次实际执行源码为 [`8bede71559374676b69d161b72103c689f2d13c0`](https://github.com/GXL911/TSFM-Harness/commit/8bede71559374676b69d161b72103c689f2d13c0)。先准备空目录、再用该版本执行；推理前确认固定 checkpoint 已在本地缓存中。

## 已完成的真实结果

[完整数据包与说明](../evidence/research_study_ett/README.md)、[自动报告](../evidence/research_study_ett/report.md)、[完整配对数据](../evidence/research_study_ett/report.json)已保存。既有锁定 CPU 环境的 67 个依赖版本已检查，固定权重 SHA256 为 `ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42`。

首次离线尝试发现当前 checkpoint 缓存缺失，112 个原生模型案例失败、32 个基线成功。完整计划、错误、执行事件和报告保存在单独归档中。补齐同一 revision 后，在新目录执行同一个冻结计划：**144/144 成功**；未改变数据、origin、模型、信息条件或指标。首次失败不从研究记录中删除。

原生模型 112 次调用仅加载一次；1 次冷调用约 3.973 秒，111 次热调用中位数约 0.234 秒。这是本机 CPU、不同信息输入混合后的调用时间，不能当成统一输入规模的模型速度排名。全执行阶段约 47.56 秒。总共请求 576 条指标记录，544 条 computed，32 条 not_applicable 来自 16 个点预测案例的两个概率指标；全部必需点指标已计算。

以下为窗口内及窗口间合并的 MAE（micro）；不同来源分开比较：

| 信息条件 / 模型 | ETTh1 | ETTh2 |
| --- | ---: | ---: |
| Chronos2 target-only | 1.266476 | 2.260371 |
| Chronos2 + past measurements | 1.264155 | 2.529980 |
| Chronos2 cyclic history | 1.320810 | 2.567301 |
| Chronos2 cyclic future | 1.388521 | 2.647417 |
| Chronos2 one-hot history | 1.252455 | 2.510846 |
| Chronos2 one-hot future | 1.252834 | 2.394108 |
| last_value target-only | 1.271542 | 2.158391 |
| seasonal_naive target-only | 2.043359 | 3.155076 |

同历史下开放循环编码未来日历，MAE 在 ETTh1 恶化约 5.13%，ETTh2 恶化约 3.12%；两个来源都是 4 个窗口改善、4 个窗口恶化。独热编码的同历史未来信息对照，在 ETTh1 平均恶化约 0.03%（6 胜、2 负），ETTh2 平均改善约 4.65%（5 胜、3 负）。因此胜率不能替代平均差值，信息消费也不能等同于精度增益。

同为未来日历任务时，独热表示的误差低于循环表示，但历史表示和变量数也同时改变，这个比较只支持表示/分组设置敏感性，不能单独证明编码机制。ETTh2 中 target-only Chronos2 的 MAE 高于 last_value；日历增益不意味着整个模型优于简单基线。后续机制研究需要独立来源、未观察窗口、控制变量数量的表示对照和考虑时间依赖的统计设计。

官方 FEV 0.10.0 的真实 Task/window/input/truth/summary 对照覆盖 **18 组、144 个预测**。MAE/RMSE/WQL 与内部 window-macro 最大差异 **4.44e-16**。例如 ETTh1 cyclic-future 的内部 RMSE micro 为 1.816132、window-macro 为 1.685135；WQL micro 为 0.188243、window-macro 为 0.326137。官方 Task summary 对应后者，不能因为同名指标就混用。

归档重放已在仅核心依赖环境中通过；实际模型、Torch、Transformers、Chronos 和 FEV 均不需要加载。可选官方核验需固定 FEV 环境。对照复核了原始窗口和最终官方 summary，仍不覆盖官方 benchmark 数据总体、多目标归约、lag、缺失值或 GIFT 官方评分。

当前交付是完整研究入口和有界复跑/表示敏感性 pilot。PR 接纳、默认分支汇合、独立跨领域机制研究、DLinear 真训练及官方 benchmark 子集仍是后续交付，不据此关闭 A7/G4。
