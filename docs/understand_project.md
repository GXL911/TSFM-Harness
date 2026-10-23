# 从一个实验理解整个项目

项目的主干是：把一个明确的预测问题编译成模型合法的请求，执行后把预测、真值、评分和失败分母保存下来，再独立复核。模型是被测对象。它不决定预测哪段、能看什么、怎样评分。

第一次阅读只沿本页的主线。三个 store、事件恢复、外部桥接和电力合同，可以等相应需求出现再读。

## 先完成一个可复核的实验

在 Python 3.10–3.12 中安装核心包，执行：

```bash
python -m pip install .
tsfm-study --demo --output .artifacts/first-demo
tsfm-study --explain .artifacts/first-demo/config.json
tsfm-study --inspect .artifacts/first-demo/study
tsfm-study --verify .artifacts/first-demo/study
```

`--output` 必须是不存在或空的目录。这里会生成 `data.csv`、可编辑 `config.json` 和已经执行的 `study/`。安装的 wheel 也包含这个示例生成器，无需 checkout、网络、模型权重或 Torch。

示例有 48 个连续小时，目标值为 0–47。两个 origin 分别为 20 和 36，每次取之前 12 行，预测之后 4 行。origin 是**第一条待预测行**的零基索引；行区间采用左闭右开：

| origin | 模型可见目标历史 | 待预测真值 | last_value 预测 |
| --- | --- | --- | --- |
| 20 | 行 [8,20)，值 8–19 | 行 [20,24)，值 20–23 | 19,19,19,19 |
| 36 | 行 [24,36)，值 24–35 | 行 [36,40)，值 36–39 | 35,35,35,35 |

last_value 与 seasonal_naive 各跑两个窗口，因此精度分母是 4 cells。MAE/RMSE 来自保存预测的独立评分。空 quantiles 表示只请求点预测；本例没有概率指标。示例用于理解执行链，不提供真实模型研究证据。

## 改动条件之前，先读计划

```bash
tsfm-study --explain .artifacts/first-demo/config.json --format json
tsfm-study --config .artifacts/first-demo/config.json --output .artifacts/prepared --prepare-only
tsfm-study --execute-prepared .artifacts/prepared
```

`--explain` 编译当前数据和配置，显示每个窗口的行范围、时间范围、目标、历史与未来协变量、静态字段、分位点、availability 和实际被遮蔽的历史单元数量。它同时列出每个模型／案例组合的声明兼容性、预计 cells 和拒绝理由。它不加载模型，也不证明权重可用、环境兼容或所有 adapter 参数正确。数据非法、配对非法或超预算时仍直接拒绝编译。

`--prepare-only` 会复制原始 CSV，固定摘要、任务、请求、模型路由和完整分母，并输出同一份可读计划。之后运行使用保留的输入；修改外面的数据不会改变已冻结实验。

改变实验时编辑外面的 `config.json`，使用新的输出目录。调整 `origins` 改变预测窗口；调整 `context_length/horizon` 改变历史／预测长度；调整 covariates 和 availability 改变信息条件；调整 models/cases 改变模型匹配。预算随模型×系列×origin 的实际计划增长。

例如在 source 中增加 `calendar: ["hour"]`，在 case 中增加 `future_covariates: ["hour_sin","hour_cos"]`，就允许模型看到未来日历。现有经典基线会拒绝这种请求；explain 会提前说明。**这些 cells 仍留在分母，执行时记录失败。** 选择 `chronos2_direct` 才有当前已实现的丰富请求路径，并且需要另行安装、核验环境与权重。不要把切换 route 当成已经通过真实验证。

## 从哪里看结果和失败

```bash
tsfm-study --inspect .artifacts/first-demo/study --format json
```

inspect 先完整语义重放，再显示结果；发现损坏就拒绝展示为 verified。视图包含逐例预测、时间、目标名、分位点、真值、预测摘要、cell 路径、失败摘要、指标完整性和机制结果。可将 JSON 重定向到 study **外面**供分析使用；不得把导出文件放进已封存 study，否则严格 manifest 校验会发现多余文件。

| 入口 | 负责回答的问题 |
| --- | --- |
| `report.md` / `report.json` | 各案例表现、比较、执行成本、缺席指标和失败分母是什么？ |
| inspect 的 `cells[].forecast` | 某个 origin 究竟预测了什么，与哪段真值比较？执行失败时为 null；评分失败仍保留预测。 |
| `cells/*.json` | 每个预定 cell 的状态、指标或错误类型／消息是什么？ |
| `frozen.json` / `inputs/` | 当时固定了哪些输入、请求、模型参数和预算？ |
| `run.json` | 执行时的源码、Python、平台和可见包版本是什么？ |
| `runtime/` | 模型收到的请求、执行事件、提交的预测是什么？ |
| `evaluation/` | 评分绑定的独立真值和指标证据是什么？ |
| `benchmark/` / `experiments/` | 计划分母、实际覆盖和自动完整性结论是什么？ |
| `probes/`（若配置） | 另外七个机制请求发生了什么？它们不进入精度分母。 |
| `manifest.json` | 已封存文件的集合和字节摘要是什么？ |

自动完整性通过不等于每个指标都有值：配置可以明确声明 optional metric，缺席仍写进报告。执行失败、评分失败、概率输出不适用和机制检验失败分别保留。不要只挑成功的窗口计算成功率。

## 顺着一条代码线读

```mermaid
flowchart LR
  C[CSV 与 JSON] --> P[compile_config]
  P --> W[窗口与模型可见请求]
  W --> F[prepare_study 冻结]
  F --> R[run_study]
  R --> A[ForecastAdapterSession]
  A --> B[baseline 或真实模型]
  B --> E[evaluate_request + 独立真值]
  E --> V[verify_study 重建评分与报告]
```

| 阅读顺序 | 文件 | 只需先回答的问题 |
| --- | --- | --- |
| 1 | [minimal.json](../examples/studies/minimal.json) | 预测问题怎样声明？该模板需自备 CSV；demo 会生成全部材料。 |
| 2 | [study/config.py](../src/tsfm_lab/study/config.py) | 来源、task、origin、请求、比较怎样编译？ |
| 3 | [protocol/window.py](../src/tsfm_lab/protocol/window.py)、[request.py](../src/tsfm_lab/protocol/request.py) | 窗口怎样截取？未来真值怎样从模型请求中移除？ |
| 4 | [study/frozen.py](../src/tsfm_lab/study/frozen.py) | 原始输入和计划怎样固定、重建？ |
| 5 | [study/execution.py](../src/tsfm_lab/study/execution.py) | 如何遍历 cells、复用 session、记录失败？ |
| 6 | [execution/adapter.py](../src/tsfm_lab/execution/adapter.py) | 请求如何经能力检查进入 adapter？ |
| 7 | [adapters/baselines.py](../src/tsfm_lab/adapters/baselines.py) | 一个具体模型怎样产生 ForecastResult？ |
| 8 | [evaluation/engine.py](../src/tsfm_lab/evaluation/engine.py) | 独立真值如何绑定预测并评分？ |
| 9 | [study/replay.py](../src/tsfm_lab/study/replay.py) | 怎样不调用模型而复核完整结果？ |

理解后再按问题扩展：数据／可见性去 tasks/data/protocol；新模型去 adapters；新指标去 evaluation；过程恢复去 runtime/execution；实验接纳去 benchmark；电力日历、信息合同和冻结去 domains/electricity；外部格式去 bridges。study 只编排既有机制，不另造预测或评分语义。

## 三种验证不能混为一谈

| 验证 | 已能确认 | 范围之外 |
| --- | --- | --- |
| prepare / explain | 数据与任务合法、精确窗口和分母、声明的能力匹配 | checkpoint 可用、真实能力或精度 |
| verify / inspect | 输入身份、事件、预测摘要、重新评分、完整分母、报告一致 | 再次推理、统计显著性、领域研究验收 |
| 后端环境检查与真实 smoke | 指定环境和权重下的有限路径 | 其他数据、其他信息条件、所有 route 普遍可用 |

`--verify-source` 另外要求当前源码字节与执行记录一致。合法源码维护后默认历史语义重放仍应通过；严格源码检查旧归档需要原执行版本与布局。

首次执行仍用 `run_study`／`--execute-prepared`，中断后用 `resume_study`／`--resume` 接着同一目录运行。已提交预测不重跑，评分、机制与报告可继续；已记录失败不自动重试，尚未提交结果的中断 attempt 保留为失败。跨进程锁只允许一个 writer；没有并行研究编排。详见 [恢复合同](study_resume.md)。

## 当前、历史和下一阶段

当前入口以本页、[配置参考](research_study_entry.md)、[维护边界](study_maintenance.md)和 [current_status](current_status.md) 为准；文档分类见 [index](index.md)。V0.x 设计／freeze 和带日期审查保留阶段背景；其中已由 #5/#6 完成的 runner／报告拆分、共享 IO、安装入口和旧 ETT writer 退役，不应再列为待做。

A7 已通过 reconstruction v2 验收：两次从原始文件准备，各 2,835 cells，完整 ledger 一致，Python 3.10／3.11／3.12 和 Windows CI 均通过。首项非能源 Seoul Bike 真实 study 已完成 196 formal cells；旧候选缺失的 v1 ledger 并未找回。第二真实原生模型 TimesFM3 已完成官方对照、ETT 16 cells＋7 探针与相同 Seoul 196 cells；接口沿用现有 native 扩展点。study 续跑现已实现；ENTSO-E 已在平台恢复后完成两区 SDAC 140/140 案例，原 599 故障和 mixed-auction 准入失败仍保留；不扩展为 38 区或真实 auction-cutoff 验证。详见[本轮实施与验收](research_round_a7_seoul.md)；已有负结果和首次失败归档继续保留。
