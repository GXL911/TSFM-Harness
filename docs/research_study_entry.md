# 可配置研究入口：固定任务、执行、报告和重放

本入口复用现有 DatasetSpec、ForecastTaskSpec、ForecastRequestPlan、模型 session、durable execution、MetricRecord 和 benchmark completeness。它将两个已有专用研究工作流中的常见操作组合为 CSV + JSON 配置；模型适配与评分语义仍由原有核心负责。

## 用户需要提供什么

| 配置 | 内容与边界 |
| --- | --- |
| sources | CSV 路径、时间列、频率；可选 SHA256、URL、revision、系列 ID 和日历派生。未提供摘要时计算摘要并固定到 frozen.json。 |
| cases | 目标、历史/未来协变量、静态特征、context、horizon、quantiles、显式 origin。origin 是第一条待预测行的零基索引。 |
| availability | 可选完整 FeatureAvailabilityRule 列表；发布滞后进入现有 mask materializer。未来目标不进入模型请求。 |
| models | 注册模型名称、实际模型 ID、adapter 参数和参与的 cases。不同案例自动复用同一路由的 session。 |
| metrics | 现有 MetricSpec 名称或 `{name, version, params}`。optional_metrics 明确允许缺席的指标；未计算结果继续保存。 |
| comparisons | 两个 case/model 端点；必须预测相同来源、目标、series/origin、horizon 和真值。require_same_history 额外核对历史、mask 和静态值。 |
| max_cells | 推理前检查的最大预测案例数；包含计划中的不兼容请求。 |
| step_group_size | 按预测步分组 MAE、RMSE、偏差；多目标分别报告。 |

未知字段、重复 ID/模型路由、错误摘要、错序或不连续时间网格、越界窗口、角色或 availability 不一致、错误配对会在编译阶段拒绝。编译不创建模型。原始 CSV 不静默排序或填补；当前 window materializer 要求窗口内原始动态值有限，再应用发布滞后 mask。面板 ID 按 CSV 字符串保留，例如 `001` 不会变成 `1`；每个系列独立生成请求，不代表联合多系列模型能力。

日历派生只依赖时间戳：`calendar` 可包含 `hour`、`weekday`（sin/cos）和 `hour_one_hot`、`weekday_one_hot`（24/7 列）。派生过程不拟合真值，列名冲突会拒绝；所用组件列表进入数据修订身份。

## 一个仅需核心依赖的例子

准备自己的 `data.csv`，至少包含 40 条连续小时数据和 `date,target` 两列。使用 [minimal.json](../examples/studies/minimal.json)：

```bash
python -m pip install -e .
python scripts/run_forecast_study.py \
  --config examples/studies/minimal.json --data-root /path/to/my-data \
  --output .artifacts/my-first-study
python scripts/run_forecast_study.py --verify .artifacts/my-first-study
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

配置和数据固定后再运行。`--source-commit` 是发布源码的审计指针，不能替代本地代码核验；run.json 同时保存本地 commit、dirty 状态、执行源码/脚本/依赖约束的 SHA256、Python 和已安装后端版本。

输出目录必须为空；已开始的目录不能再次执行。当前研究入口是单进程、单次执行，不提供自动重试或断点续跑。底层 runtime 的恢复机制仍可通过 advanced API 使用。本入口捕获单个模型/评分异常，保留结果并继续其余案例；系统中断不会被伪装成完整研究。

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

`--verify-source` 要求当前执行源码集合与记录完全一致；版本变化后可在记录的 source commit 上核验。默认核验仍检查数据、事件、预测、评分和报告，但不把当前源码和过去源码宣称为同一版本。archive 使用固定元数据，拒绝链接、重复路径和路径穿越。未来数据也包含在可移交数据包里，因此数据包需遵循源数据自身的分享权限。

## 官方 FEV Task 对照的限定范围

可选 [compare_fev_study.py](../scripts/compare_fev_study.py) 会将保留的 CSV 转为本地 Parquet，通过真实 `fev.Task` 的窗口 materialization、`get_input_data`、`get_ground_truth` 和 `evaluation_summary`，与保存的请求和预测逐项对照。

当前限定：单系列、单目标、规则间隔 origins、无发布滞后/静态特征，所有预测均已提交且评分。对照 MAE/RMSE/WQL，**比较官方 summary 与内部 window-macro**。多目标、lag、缺失值、其他指标和官方 benchmark 数据总体均未据此声明兼容。

```bash
python scripts/compare_fev_study.py .artifacts/my-ett-study --output .artifacts/my-ett-fev.json
python scripts/verify_forecast_study_bundle.py study.tar.gz --official-fev
```

官方依赖可使用已有 [CPU 锁定环境](../constraints/chronos2_native_cpu.txt)。FEV 0.10.0 要求正数 num_proc；datasets 4.4.1 即使 1 也启动多进程。对照器仅在加载预处理期间，用局部 Dataset.map 包装将 num_proc 改为 None，串行执行相同上游 callback。窗口构造和评分代码保持原样；证据明确记录这个执行设置。检查输入时读取 Arrow 原始值，避免 Hugging Face numpy 展示格式引入 float32 转换；官方 scorer 本身也直接读取 Arrow 表。

这是一项使用官方软件的协议差分，仍不是官方 FEV benchmark 子集验收，也不关闭 G4/A7。

## 本次真实验证的固定设计

[ett_information_v1.json](../examples/studies/ett_information_v1.json) 在推理前固定：ETTh1/ETTh2 两份摘要锁定 CSV，8 origins，context=168、horizon=24，固定 Chronos2 revision。7 种信息/输出条件 × 2 来源 × 8 窗口 = 112 次 Chronos2；两个 target-only 基线各 16 次，共 144 个案例。保持全部配对和失败分母。

两个问题预先写在配置中：同历史下开放未来日历是否改善误差；循环/独热表示是否产生不同误差。ETTh1 既有结果已被观察过，它是复跑；ETTh2 与之同领域同来源。独热表示使日历变量从 4 增至 31，不能单独识别编码机制的因果效应。预训练重合未知，不调参、不选择 checkpoint、不做显著性声明。

获取配置中锁定的数据：

```bash
python scripts/download_study_sources.py examples/studies/ett_information_v1.json --data-root .artifacts/ett-data
```

Chronos2 安装与固定 checkpoint 下载见 [已有真实闭环文档](chronos2_native_closure.md)。新的实际结果、归档摘要和源码指针将在真实执行核验后提交，未运行的能力继续保持未验收。
