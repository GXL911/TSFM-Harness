# TSFM-Harness：项目方向、架构与数据审查

审查日期：2026-10-05。性质：**基于当前代码与证据的审查建议，尚未接纳的重构与研究提案**。

审查基线是研究入口分支的发布提交 `4a9c14f1f3880c5b35244d27e7245a4abf082ca5`，不是默认分支。远端核验时，main 仍为 `2dbc7b2ab8046d518a4e7e1a4530c88102a3aced`；[PR #2](https://github.com/GXL911/TSFM-Harness/pull/2) 与 [PR #3](https://github.com/GXL911/TSFM-Harness/pull/3) 均 open / draft / 未合并。本文没有改变 A7、G4 或真实后端候选的接纳状态。

## 1. 核心判断与方向

项目已经有较强的预测合法性、输出语义和证据边界。当前主要矛盾是：**研究工作流与项目导览尚未充分收敛，真实研究覆盖比基础设施覆盖窄**。继续增加模型名字、版本阶段和治理对象，会扩大维护成本，未必使一个研究问题更容易回答。

建议将项目定位明确为：

> 在明确的数据、信息集与评估协议下，比较时序预测系统，并让模型、信息与协议变化的影响能够被追踪、复核和研究。

其中有两个相互支持的产出：

- 工具产出：从数据和配置到合法请求、预测、指标、失败分母、报告与重放的一条稳定研究路径。
- 研究产出：少量预先固定的实验，区分信息增益、输入表示/通道组织效应、模型建模效应和评估口径差异。

电力领域应保留为有价值的压力测试前端：真实发布时间、DST 和变动 horizon 都会检验通用核心。它不应继续决定整个项目的读者入口与研究范围。近期研究也应从一般时序预测问题出发。

在定位上，优先把已有强项做成外部研究者可以使用的能力。独立 leaderboard、生产服务、分布式训练平台和大而全的数据平台均不进入下一轮交付。基础设施必须对应实际工作负担或正确性缺口。

## 2. 当前项目究竟由什么组成

基线有 287 个 tracked files；`src/tsfm_lab` 共 19,388 行 Python，23 个 Python 脚本、71 个 Python 测试文件、35 份 `docs/*.md`。行数包括空行、注释和文档字符串，只用于定位维护热点，不作为架构质量评分。

| 层 | 代码所有者 | 它回答的问题 | 审查结论 |
| --- | --- | --- | --- |
| 数据与任务 | `tasks/`、`data/` | 数据身份、目标、角色、context/horizon、发布时间与系列身份是什么？ | 保留 |
| 窗口与请求 | `protocol/` | 对一个 origin，哪些内容允许进入模型？哪些内容只用于评分？ | 保留 |
| 模型与输出 | `adapters/`、`core/result.py` | 模型如何消费请求？点预测和概率输出具体是什么？ | 保留并用真实证据逐条扩能力 |
| 执行 | `runtime/`、`execution/` | 哪个计算实际发生、预测是否持久化提交、能否恢复？ | 保留；让普通研究用户通过工作流使用 |
| 评分与实验 | `evaluation/`、`benchmark/` | 对哪些真值评分、如何归约、计划分母是否完整、哪些比较成立？ | 保留；汇总展示由研究层负责 |
| 研究工作流 | `study/` | 怎样把上述对象组合成一次可配置的研究？ | 下一轮最值得整理的层 |
| 领域前端 | `domains/electricity/` | 物理市场日历、源数据与发布时间怎样编译到通用请求？ | 保留独立边界 |
| 外部翻译/诊断 | `bridges/`、`diagnostics/`、`verification/` | 如何检查外部语义、后端环境和特定机制？ | 收敛编排，保留不同证据用途 |

```mermaid
flowchart TD
    S["原始数据与来源"] --> W["任务与窗口"]
    W --> R["模型可见请求"]
    W --> T["评估真值"]
    R --> M["模型会话与执行"]
    M --> F["预测结果"]
    F --> E["同一评分核"]
    T --> E
    M --> D["持久化执行事实"]
    D --> P["研究报告与重放"]
    E --> P
```

研究入口是这些机制的组合层，不拥有第二套任务、执行或评分真值。单次轻量调用仍可使用同一 `ForecastRequest` / `ForecastResult`，无需先理解全部持久化对象。

### 应保护的设计

`materialize_window` 与 `build_forecast_request` 分开模型输入与评分真值；未来目标不属于请求字段。availability mask 与发布滞后由任务/协议生成，后端不能自行决定 origin 或合法信息范围。

`ForecastAdapterSession.execute` 在加载重模型前做能力检查，使用请求副本并核对调用前后的指纹。`ForecastResult.validate_request_alignment` 严格匹配 horizon、目标顺序和分位点。兼容矩阵路径拒绝丢弃协变量、静态特征和不可见历史。

执行事实由事件与 committed artifact 共同定义。provider 返回成功和磁盘上出现一个文件，都不自动等于 `JobCommitted`。评分消费明确的预测/真值身份；metric records 保存状态、充分统计量与归约语义。实验在运行前固定完整预期分母。

这些边界不应为了减少文件数而合并。`FileRunStore`、`FileEvaluationStore`、`FileBenchmarkStore` 分别持有不同事实；共享技术 IO 足够，无需引入统一 `BaseStore`。

## 3. 有证据的重构发现

优先级 P0 指影响用户理解或证据接纳的即时整理；P1 指下一轮可单独审阅的小增量；P2 指具备相应实际需求后再处理。以下多数是维护和使用风险，不是已经造成错误预测的证明。

| 优先级 | 发现与具体入口 | 实际影响 | 建议及验收 |
| --- | --- | --- | --- |
| P0 | `REVIEWER_GUIDE.md` 的首读链直接进入 Job/events/governance，末尾仍把下一阶段表述为 Electricity；README 已有通用 `study` 路径 | 新读者容易把领域工作与内部机制当成全项目主方向 | 分开研究者与维护者阅读路径；导览指向当前分支/候选状态，历史冻结文件保持原样。本次只做导览修订 |
| P0 | PR #2/#3 未汇入默认分支；`.github/workflows/ci.yml` 只自动覆盖面向 main 的 PR；`evidence/accepted/` 尚无已审阅 manifest | 默认下载体验、候选能力与正式接纳不一致 | 在最终汇合 checkout 运行兼容性检查、历史重放和候选审查；记录实际 CI 状态，不能把本地通过写成 hosted CI 通过 |
| P1 | `diagnostics/chronos2_native_ett.py` 942 行，含编译、运行、机制探针、评分对照、报告与验证；`study/runner.py` 512 行，重新编排执行/评分/实验证据/重放 | 两套流程都调用同一核心，但编排、格式与修复路径重复；新数据可能再次变成专用大模块 | 新实验统一走 `study`。先把机制探针保留为单独研究配方；旧入口与归档 verifier 保留为兼容读者。以旧快照重放、144-cell 报告等价和失败分母不变验收 |
| P1 | `study/runner.py` 同时承担冻结、源码/环境记录、执行、独立重放；`study/fev.py` 导入 `_load_frozen`、`_run_id` 等私有 helper | 外部对照耦合执行实现；改重放和改执行容易相互影响 | 拆出小型 frozen-study reader、provenance 和 replay 模块；现有 `prepare_study/run_study/verify_study` facade 不变。只拆职责，不引入通用 Pipeline 框架 |
| P1 | `_internal/canonical.py` 已存在，但 benchmark control/governance、evaluation records/aggregation、execution contracts/worker/persistent 等仍直接实现相同 JSON 编码或 hash；`runtime/store.py` 也保留独立 directory fsync | 技术规则变化需多处维护，与“一个机制一个实现”的既有原则有差距 | 逐模块委托已有 helper；保留异常类型/消息、normalization 顺序、身份 payload 与全部历史 bytes/hash。`evaluation/plan.py` 的 normalize 不能因机械替换被删掉 |
| P1 | `study.config.load_source` 只支持 CSV 并假设 UTF-8；`_repository_provenance` 根据源码目录寻找 `pyproject.toml` 与 Chronos CPU lock；CLI 位于 repo scripts，wheel 没有安装它们 | 当前是源码 checkout 工作流；不能据此声称任意安装方式和原始数据都可直接运行 | 下一个跨域数据只加明确转换配方；先声明 checkout 范围。若要支持 wheel，再验收安装后的入口、包资源与 backend-specific provenance，避免把所有 study 绑定 Chronos lock |
| P1 | `study.fev.compare_fev_study` 以局部 `patch.object(datasets.Dataset, 'map', ...)` 串行运行上游预处理，并限定单目标/单系列/规则 origins | 软件对照真实有效，但兼容 workaround 和已证明语义范围容易被误读为普遍兼容 | 封装版本检查与串行加载兼容逻辑，记录原始/实际执行设置；增加一个真实官方数据任务后再扩大协议声明。翻译 `bridges` 与官方执行 comparator 分别保留职责 |
| P1（训练交付时） | `BaseZeroShotForecaster` 只有 load/unload/forecast；没有真实训练截止、fit preprocessing、validation selection 与 checkpoint 证据路径 | 无法把 DLinear 等学习模型当作已有合法比较项 | 独立的小训练脚本产生冻结 checkpoint/训练记录，预测阶段通过现有会话消费。先一个 DLinear，不建立通用训练平台 |
| P2 | `api.forecast_request` 经 `execute_forecast_request` 每次创建并关闭 session；study 通过 shared provider 已复用 session | 用户直接在窗口循环中调用一发式 API，会重复加载模型 | 增加一个显式会话使用例子，复用现有 `ForecastAdapterSession`；无需新缓存层。以 N 个窗口一次 load 且预测不变验收 |
| P2 | `core.registry` 是 backend dispatcher，存在 core→adapters 与 adapters→core 的包级依赖；静态边界测试只覆盖 registry 中部分禁止关系 | “core” 包并非纯粹的无依赖语义层；声明的完整规则未全部被执行测试覆盖 | 有插件/扩展需求时把 registry 分派归入适配器边界并保留旧导入 shim；补全既有禁止边的静态测试，避免新增过大的分层体系 |
| P2 | study 在加载全部 CSV、复制各 case frame 并物化所有 requests 后才检查 `max_cells`；同一次流程多次重新编译 | 小研究已可运行，但 max_cells 不是数据读取/内存预算 | 先测真实较大 panel 的编译时间/峰值内存；有负担再提前计算分母与减少重复解析。保留 independent replay 的重新编译，不为了速度信任保存请求 |

### 重构必须采用的迁移方式

1. 每次只处理一种职责或机制，先记录当前输出与身份。
2. 保留 v1 配置、CLI 与历史归档读者；不原地重写已发布数据包。
3. 核对 job/request/task/artifact/metric/experiment 的语义身份和评分；加入实际失败与篡改场景，而不是只检查“调用了新 helper”。
4. 明确源码 hash 必然随源码重构变化。历史 `--verify-source` 应在归档记录的 source commit 上运行；在新源码上做语义重放，不宣称源码相同。
5. 新实验发布新源码和新证据版本，再决定旧专用 writer 是否弃用。不要为了统一 writer 破坏旧 reader。

本轮还做了安装布局探针：将包放进临时 `site-packages/tsfm_lab`，在该布局调用 `_repository_provenance`，得到缺失 `constraints/chronos2_native_cpu.txt` 的 `FileNotFoundError`。这复现了源码根目录假设；它不是一次 wheel build/install 验收。当前应明确源码 checkout 使用范围，随后按实际分发需求修正 provenance。

本次没有实施上述核心重构，没有新增模型或改变预测/评分实现。源码扫描也不等于逐个下载并验证所有 TSFM。

### 当前模型覆盖

| 路由 | 请求消费范围 | 真实证据范围 |
| --- | --- | --- |
| `last_value`、`seasonal_naive`、`moving_average` | target-only；无训练；残差构造分位点属于控制模型的输出语义 | 前两条参与已保存的 ETT/DE-LU 运行；不能把经典控制的概率输出等同于原生概率模型 |
| `chronos2_direct` | 一组多目标/数值协变量；past/future covariates、历史 mask、point-only；静态与联合多系列仍拒绝 | pinned Chronos2 真实 CPU 候选闭环；48-case 重跑与 144-cell 工作流；机制探针检验部分行为 |
| `chronos2`（AutoGluon）、`timesfm`、`moirai2`、`toto2` | 当前注册路径通过 target-only 矩阵兼容；上游家族能力不能直接用于本仓库准入 | 本次没有真实 checkpoint 新执行，不能把接口/替身测试写成四条真实请求原生闭环 |

共八条注册路由，其中三条经典控制、五条 TSFM 接入路径；只有一条当前 request-native 路由。注册数量、source-level capability、实际 checkpoint 运行和 reviewed acceptance 是四个不同状态。已有 core 能表达 static/panel，也不表示模型已有 static/joint-series 证据。

## 4. 数据集账本：已有、已检查、尚未接入

机器可读清单：[dataset_inventory_v1.json](../data_manifests/research/dataset_inventory_v1.json)。它是审查用来源/状态摘要，不替代已有 DatasetSpec、freeze 或研究包身份。

| 数据 | 当前真实状态 | 当前用途 | 不能据此声称 |
| --- | --- | --- | --- |
| ETTh1、ETTh2 | 各 17,420 小时；固定 CSV SHA；2×8 origins；Chronos2 + 经典基线共 144 cells 归档并可重放 | 请求原生信息条件、表示差异、研究入口复用 | 两份独立领域；官方 ETT 长期预测协议；未见过的确认性研究；预训练不重合 |
| DE-LU SMARD | A5 manifest：2024-01-01 至 2026-08-30；H60 15,335 + M15 32,064 行；A6 5 cases / 10 观测 | 真实来源、DST、市场物理时间、可变 horizon 的压力测试 | 47,399 个预测案例；真实 TSFM 完整市场 benchmark；已有合法 ENTSO-E future-known 数据 |
| fake holdout / battery-like / SMARD fixtures | 合成或边界测试 | 契约、回归、错误注入 | 真实模型研究的额外数据家族 |
| FEV/GIFT bridges 与 ETT FEV 对照 | 定义翻译与软件协议差分；ETT 对照覆盖 18 groups / 144 forecasts | 输入窗口与 scorer 口径核对 | 官方 benchmark 数据总体已经跑完 |
| UCI Seoul Bike Sharing Demand | 本轮下载并检查原始来源；尚未生成 study、预测或接纳清单 | 下一项跨领域候选 | 已完成跨领域预测闭环 |
| 官方 FEV `hospital_admissions_1W` | 本轮检查官方任务定义；尚未下载其数据 revision/物化窗口 | 外部协议与 panel 工作负担候选 | 已完成官方数据子集对照 |

DE-LU 的本轮检查是 committed A5/A6 文档的身份与绑定验证。仓库未随这些 manifest 提供两份完整原始 SMARD CSV 和 A6 全部 durable store；本轮没有重新抓取市场源字节并重跑十个预测。不要把轻量 validator 的通过写成一次新的完整数据重建。

ETT 实际字节检查：2016-07-01 00:00 至 2018-06-26 19:00；无缺失、重复时间或非小时相邻间隔。目标 `OT`；HUFL/HULL/MUFL/MULL/LUFL/LULL 是当前历史输入。上游 pinned `LICENSE` 为 CC BY-ND 4.0；后续证据发布应补齐原数据归属与许可元数据，不把项目 LICENSE 当成所有输入资产的许可。

### 为什么首尔单车是优先候选

[官方 UCI 来源](https://archive.ics.uci.edu/dataset/560/seoul+bike+sharing+demand)提供逐小时需求、天气与日历信息，并标注 CC BY 4.0。本轮实际 CSV 检查：

- 2017-12-01 00:00 至 2018-11-30 23:00，共 8,760 个连续小时；0 重复时间、0 非小时间隔、0 缺失单元。
- 295 个零目标小时；`Functioning Day=No` 也为 295 行。保留这些记录，区分普通预测误差与停运时段误差，不按结果删除困难样本。
- 原始 CSV 使用 cp1252 编码，日期与小时分列，需要显式、可追踪的转换；当前 generic loader 不能直接把它当 UTF-8 标准 CSV。

接入时目标为 rented bike count。天气实测值先只作为历史 observed covariates；未来 known covariates 首先只用由时间可确定的日历。原始数据没有证明未来天气预报或停运安排在 origin 已公布，不能将这些字段直接晋升为已知未来。

历史传感器与需求计数的实际发布延迟也未由 UCI 数据证明。若设 lag=0，应将研究表述为理想化 retrospective 条件；人工增加 lag 是可见性诊断，不是对实际运营发布时间的复原。

首轮不同时引入 M5、全部 Monash、全部 GIFT、多个天气和交通集。保留 ETT 复跑、接一个不同领域候选、再接一个限定官方任务，已经能检验复用与外部对照。新增数据应回答具体假设，并预先固定总体、目标、origins 和预算。

### 官方任务不能仅按常见指标名接入

本轮读取 [FEV 任务定义](https://github.com/autogluon/fev/blob/510551bead24571ab0b9b0a4347cec95b08fc1cb/benchmarks/fev_bench/tasks_mini.yaml)：`hospital_admissions_1W` 使用 horizon=13、16 windows、seasonality=1、9 个分位点，主指标 SQL，并带 MASE/WAPE/WQL 的定义。当前内部 evaluator 没有 SQL；现有 FEV bridge 也未声明 MASE/WQL 全范围等价。

因此这是一项**待做的官方协议候选**，不能把当前 ETT MAE/RMSE/WQL 差分换上它的名字就宣布完成。先保留官方完整任务参数、数据 revision 与 ID 分母，再比较官方/内部实际输入与真值；主指标必须明确采用官方 scorer 证据或新增经过差分验收的版本化内部定义。若只选择部分 IDs，应称预先声明的 population subset；若改变 windows/horizon，应称派生任务。

## 5. 从现有结果提出可辨别的研究问题

现有证据已经支持“真实模型消费了这些信息，合法预测可以保存和复核”。它还不能独立回答“为什么这些信息改善或恶化”。循环编码的未来日历 MAE 在 ETTh1/ETTh2 分别恶化约 5.13%/3.12%；独热条件同时将日历通道数从 4 改为 31。ETTh2 target-only Chronos2 的 MAE 还差于 last_value。所有这些结果都应保留，不反向挑选数据或条件来制造模型增益。

建议下一项研究聚焦：**在同一目标与历史下，合法额外信息什么时候有用；输入表示和通道组织是否改变这一结论？**

| 竞争解释 | 能区分它的实验 | 需要固定/保存的条件 |
| --- | --- | --- |
| 未来变量提供了有用信息 | 同模型、相同历史/编码/通道角色，将未来真实合法日历与 history-only 条件配对；另做未来值扰动诊断 | 完全相同目标窗口与历史 mask；所有请求与预测；扰动仅属于诊断，不冒充合法真实场景 |
| 结果主要受表示影响 | 循环/独热表示对照，同时加入明确的常量或重复通道数量控制 | context、horizon、checkpoint、预算固定；分别报告编码与通道数，不能把控制当成已消除全部混杂 |
| group 内增加通道产生模型行为变化 | 保持目标与有用变量，加入无额外信息的控制通道，检查预测变化与误差 | 上游 grouping、输入规模、单位/缩放、成本；扰动改变分布时只做诊断解释 |
| 观察协变量的帮助依赖可见性 | 在同一 source/windows 下做少量 lag 条件配对 | 理想化 lag 与真实发布证据分开；mask 隐藏值泄漏探针必须通过 |
| 改善只发生在特定时段或模型 | 保留窗口配对，报告 horizon 分组与正常/停运等切片，加入训练基线 | 切片预先声明；失败也进入分母；训练资源和 zero-shot 资源分别报告 |

先固定一个 context/horizon 与少数条件，看到哪一个竞争解释值得进一步区分，再扩大 context/horizon。不要一开始展开数据×模型×信息×表示×context×horizon×seed 的全部乘积。

统计单位是系列/origin 窗口，不是 24×8 个独立时点。即使目标窗口不重叠，季节与时间依赖仍可能存在。后续区间估计要保留模型/条件配对，并根据实际系列数与时间结构选 block 或 cluster 分析；数据家族少时只作有界结论，不把大量 windows 当成大量独立领域。跨数据集不合并不同单位的 raw MAE，可使用预先指定基线的相对误差，并明确归约和零分母规则。

ETTh1 结果已经看过，继续使用它属于复跑/探索。确认性研究必须在运行预测前固定尚未查看结果的评估窗口、处理方案和主对比；换一个文件名不会让探索变成确认。

## 6. 学习成熟仓库的具体机制

| 来源 | 借鉴对象 | 项目落点 |
| --- | --- | --- |
| [FEV](https://github.com/autogluon/fev) | Task → windows → predictions → summary 的使用路径；跨任务比较有明确分母和归约 | 研究者只需理解一次 study 的输入和结果；进一步统计分析放在报告层，不改任务真值 |
| [GIFT-Eval](https://github.com/SalesforceAIResearch/gift-eval) | 数据类、真实 train/val/test materialization、forecast/scorer 一起定义 benchmark；预训练污染与是否使用该任务训练集分别记录 | 外部协议必须落到真实数据、官方窗口与评分；不按相同 metric 名称推导相同口径 |
| [Time-Series-Library](https://github.com/thuml/Time-Series-Library) | `data_provider`、`exp/exp_long_term_forecasting.py` 与模型实现分离；DLinear/PatchTST/iTransformer 的真实训练路径 | 先固定一个训练实现和训练截止，保存 scaler、validation selection 与 checkpoint，再接现有预测请求 |
| [Chronos 原生仓库](https://github.com/amazon-science/chronos-forecasting) | 原生目标/协变量接口与 grouping 行为 | 追踪合法字段真正进入何处，明确组内多目标和跨系列输入不同，记录实际模型版本 |

这些机制不能直接变成项目已有能力。上游的完整 benchmark、概率模型性能或多任务支持，也不属于本仓库当前证据。

## 7. 接下来按四个有边界的交付执行

### 交付 R0：接纳路径与导览收敛

整理 PR #2/#3 与 G4/维护分支的汇合顺序，明确最终集成 checkout。保留源版本与候选证据，不自动升级 A7/G4。使用真正对应最终 tree 的本地/hosted 状态；审查真实后端 manifest 是否满足既有接纳要求。导览只保留一条默认完整研究路径和一条高级维护路径。

验收：新研究者从该版本进入能找到配置、数据取得方法、运行、报告、重放和能力限制；历史身份/证据检查通过；分支/候选/接纳状态不混淆。

### 交付 R1：小范围工作流整理

把 frozen input reader、provenance、execution、replay 的职责分开，保持 v1 facade/配置和归档读者。新配方统一通过 study 运行；机制探针独立于主评估分母。逐模块共享 canonical/IO helper，不同时改语义。

验收：144-cell archive 与首次失败 archive 可重放；预测、指标、配对、状态与身份保持一致；mask/顺序/point-only/篡改回归通过；轻量重放不导入 Torch/Chronos/Transformers/FEV。优先使用已有测试与实际快照，不为了文件移动添加镜像实现的测试。

### 交付 R2：一个跨领域数据闭环与预先声明的研究

接入首尔来源，保留原始 bytes、UTF/时间转换配方、归属/许可、派生 SHA 和角色准入。首先完成一个小型 baseline + pinned Chronos smoke 与独立重放。成功后冻结主研究的窗口与预算，再运行固定信息对比；8,760 行不等于 8,760 独立样本，停运小时不自动剔除。该候选的已有 source inspection 不是这一交付的完成。

验收：不用改核心即可替换 source 与配置；合法 future role 能解释；全部计划分母可重放；负结果保留；来源独立于 ETT 的同时，不夸大为广泛跨领域效能结论。

### 交付 R3：一条 DLinear 训练闭环，再一个官方协议任务

训练阶段固定 chronological train/validation/test、标签截止、预处理 fit 区间、随机种子、超参搜索预算、early stopping、源码与 checkpoint SHA。预测时只加载冻结 checkpoint，不能在每个评估 origin 上悄悄 fit。首先比较同一 target-only 点任务；未提供概率输出的指标记录 not_applicable。Foundation model 的预训练资源与本地训练预算分别报告。

验收：另一人能重建训练状态并核对所有训练标签止于合法截止；重新加载 checkpoint 产生可评分的现有格式结果；同一评估窗口进入研究报告。随后才做官方 FEV/GIFT 数据任务，从总体/窗口到 scorer 完成差分；不把仅两个部分的通过说成整个官方 benchmark 兼容。

PatchTST 随后用于检验 patching/通道独立假设；iTransformer 在跨变量研究问题与训练比较条件明确后加入。普通 DLinear 的 target-only 实现不会因为注册到 harness 就突然消费 known-future 协变量，这类能力要独立设计和验证。

每项交付完成后再扩大 scope。下一步的具体工程任务是 **R0 接纳/导览收敛 + R1 的 frozen-reader/replay 职责拆分**；下一步数据任务是 **首尔显式转换与 baseline smoke**。无需等待所有 P2 重构才能做真实研究，也不要一边不断增加新实验入口一边维持全部旧编排。

## 8. 本轮实际完成与检查范围

- 全体 Python 源文件的结构/包依赖/重复 helper 扫描；关键任务、窗口、请求、adapter session、协调执行、评分归约、study 与历史 ETT 工作流审阅；核对真实数据 manifest、归档、导览和 CI trigger。
- 远端 main/PR #2/#3 状态核验；ETTh1/ETTh2 原始 CSV 字节与时间网格检查；首尔原始 ZIP/CSV 检查；FEV pinned 官方任务 YAML 读取。
- 核心依赖环境：`446 passed, 1 skipped`，跳过项是可选 FEV 测试。本轮没有重新运行模型推理，也没有新建模型环境。
- 临时 installed-style 包布局复现 provenance 的源码根目录假设；不是 wheel build/install 或分发验收。
- `verify_forecast_study_bundle.py ... --verify-source` 核验 1,473 文件、144/144 evaluated 与 completed run；A5/A6 manifest validator 通过。这两种核验的证据范围不同，详见数据章节。
- 本次新增审查与数据清单、修订导览；没有改模型源码、评分、任务身份、既有归档和正式接纳状态。

审查不是安全/性能全覆盖认证。wheel 使用、跨机器一致性、其他 TSFM 真实 checkpoint、实际训练、原始缺失数据、联合多系列、静态特征以及官方 benchmark population，仍需各自独立证据。
