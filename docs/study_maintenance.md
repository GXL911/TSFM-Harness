# 研究入口的维护边界

本批重构处理重复技术实现、研究入口职责混杂和安装布局故障。任务、请求、执行事件、预测、评分、实验身份仍由原来的核心模块负责；公开 `prepare_study`、`run_study`、`verify_study` 和历史结果格式继续兼容。

## 修改应该放在哪里

| 需求 | 维护位置 | 边界 |
| --- | --- | --- |
| 配置结构、转换配方、预算 | `study/schema.py` | 明确超预算时不读取数据；隐式 panel 在读取系列身份后、物化窗口前检查 |
| CSV 解码、显式转换与日历派生 | `study/source.py` | 原始字节不改写；编码、列名、日期+小时、时区配方进入数据修订身份 |
| 任务、窗口、请求和配对合法性 | `study/config.py` | 编译不加载模型，复用既有 materializer 和计划 |
| 留存输入、冻结计划、从数据重建身份 | `study/frozen.py` | 使用原来的任务、请求和计划身份 |
| checkout / 安装包来源与环境记录 | `study/provenance.py` | 记录实际存在的源码；不把 lock 摘要当作环境验收 |
| 文件布局、JSON 写入、完整文件清单 | `study/artifacts.py` | 委托共享编码和原子 IO，不定义新的语义身份 |
| 会话、逐案例执行与结果留存 | `study/execution.py` | 调用既有 coordinator、provider 和各自的 store |
| 独立重放、重新评分、分母和报告核验 | `study/replay.py` | 从保留事实重建结果，无需加载模型 |
| 验证后的内部结果 | `study/outcomes.py` | StudyOutcome 不替代持久化的事件、预测或指标 |
| 汇总、配对、成本分析 | `study/analysis.py` | 复用 canonical metric aggregation；micro / macro 分开，缺席保留分母 |
| Markdown 渲染 | `study/report.py` | 不计算评分，不读取模型或 store |
| 机制请求转换、纯检验、执行与重放 | `study/probe_plan.py` / `study/probes.py` | 七个独立冻结请求；复用同一 session，单独 run/store，完全不进入精度分母 |
| 模型证据核验 | `adapters/evidence.py` + 对应 adapter | 通用重放调用分派；扩模型时在 adapter 附近增加 verifier |
| FEV 软件兼容 | `study/fev_compat.py` | 仅支持已验证 fev 0.10.0 / datasets 4.4.1；未知版本提前拒绝 |
| 用户命令行 | `study/cli.py` | wheel 的 `tsfm-study` 与 checkout 脚本共用实现 |
| 归档、官方对照 | `study/bundle.py` / `study/fev.py` | 使用 frozen reader 和 replay，不依赖 runner 的私有实现 |

`study/runner.py` 保留为三个公开函数的兼容导入。新增编排逻辑放到对应职责模块。需要增加模型能力时修改 adapter；需要增加评分语义时修改 evaluation，不在 study 中复制。

## 如何控制重复

相同 JSON 字节规则交给 `_internal/canonical.py`；特定领域的参数规范化和异常信息留在原来的所有者中。无需转发的私有 helper 通过导入别名保留名称。文件原子替换交给 `_internal/durable_io.py`；runtime 仍保留历史事件的缩进和换行，worker 和 study 也保留各自的换行规则。

不要为了减少文件数把 task、request、forecast、metric 和 experiment 合为一个对象；也不要为了统一写法将三个 store 改成通用基类。它们持久化的事实不同。精简针对相同机制和重复编排，保留有用的职责分工。

旧 `diagnostics/chronos2_native_ett.py` 已退役编译、推理、探针执行和候选 manifest 写入，仅保留历史 v1 归档 reader、原评分计划和原汇总核验。`scripts/run_chronos2_native_study.py` 只接受 `--verify`；新运行使用 `tsfm-study`。历史归档、预测、报告和身份不转换、不覆盖。

[探针配置](../examples/studies/ett_mechanism_probes_v1.json) 从一个合法 scored request 固定七项转换：原未来、扰动未来、NaN 掩码、隐藏有限值、point-only、原目标顺序、倒置目标顺序。父任务的发布滞后与未来可见范围保留；反事实未来具有单独数据修订身份，不生成评分真值。配置必须声明独立 `max_probe_cells`，七个请求/任务/路由/job ID 在加载模型前进入 frozen.json。

执行失败继续保留全部计划探针；所有预测提交后才运行纯机制检验。检验失败也保留预测和失败原因。报告与 CLI 分别呈现精度完整性与机制状态。重放重新构造变换、核验事件/身份/后端证据/成本，重新计算检验结果，不信任保存的 passed 标签。未来扰动敏感性不意味着精度增益；两个目标的顺序检查不代表联合多系列能力。

## 兼容性验收

- `test_identity_compatibility.py`、`test_compression_closure.py` 固定历史身份与预测字节；`test_canonical_compatibility.py` 额外固定 Unicode、数值编码、异常与 NumPy 参数规范化。
- `test_study_refactor.py` 保护提前预算、转换配方、父任务可见范围、探针独立分母/失败保留/篡改拒绝、适配器证据和 FEV 临时包装恢复。
- `test_architecture_dependencies.py` 防止核心执行依赖 study、通用 study 依赖数据专用编排、渲染层计算评分、通用重放新增模型名称分支、旧 writer 复活。
- `test_study_workflow.py` 核验冻结、会话复用、缺席概率指标、执行/评分失败、完整分母和篡改拒绝。
- `test_archived_research_study.py` 重放既有 144 案例成功归档和 112 失败 / 32 成功归档，重新核对原始请求、预测、指标和报告；不导入模型后端。
- `test_study_installation.py` 在没有 checkout 文件的安装布局中执行 API / CLI，并检验修改源码后严格核验拒绝、默认语义重放仍可进行。
- `test_study_artifact_io.py` 注入原子发布失败，验证旧文件字节保留、临时文件清理以及 writer 各自的换行契约。
- `test_persistent_subprocess_provider.py`、runtime / evaluation / benchmark store 测试核验持久化与执行边界。

重构会改变当前源码摘要。默认历史重放仍须通过；`--verify-source` 应在归档记录的原执行源码与布局上通过，在这次新源码上拒绝旧归档是正确行为。不得重新生成历史证据去掩盖差异。

安装式验收需要实际构建 wheel，在仓库之外安装，再运行 `tsfm-study`、严格源码重放和 archive / verify。复制包的回归测试保护路径边界，不能代替 wheel 的发布验证。CI 的 Python 3.11 检查已加入构建 wheel、全新 venv 安装、仓库外控制台执行、严格源码重放和 archive/verify；本地使用同一 `scripts/check_installed_study.py` 验收。该安装 smoke 使用经典基线和人工数据。真实模型迁移证据另行记录。

这些检查不改变 A7 / G4 人工接纳状态，也不扩大真实研究的数据覆盖。训练路径、官方 benchmark 数据任务、断点续跑和多进程研究编排仍不在本批范围。

## 第一批验证记录（2026-10-05，PR #5）

仅核心依赖环境全套测试 **468 通过、1 个可选 FEV 测试跳过**；既有锁定 CPU / FEV 环境全套测试 **469 通过**。Ruff 与 `git diff --check` 通过。上述结果是本地执行，不代表堆叠 PR 的托管 CI 已运行。

旧 native v1 bundle 的 898 个清单载荷、两个各 48 案例的运行均通过独立核验，48 对重复预测仍逐字节一致。新 study 的成功归档和首次失败归档通过全套测试内的独立核验，分别保持 144 成功、112 失败 / 32 成功。没有改写归档、已有报告或预测，也没有重新运行 Chronos2。

构建并在仓库外安装实际 wheel 后，最小配置完成 4 个经典基线预测、报告、严格源码核验及 archive / verify；运行不需要 checkout 脚本或 CPU lock，未导入 Torch、Chronos、Transformers、FEV。该安装 smoke 使用人工数据，验证使用路径，不是新增真实研究证据。

按 `src/` 与 `scripts/` 的全部 Python 文本行计，生产代码由 **21,678 行变为 21,651 行，净减少 27 行**；新增回归测试另计。`runner.py` 的 512 行被分离到职责模块，剩余 10 行是兼容入口，不能算作删除了 502 行逻辑。本批的主要收益是九处编码规则委托共享实现、原子 IO 复用、职责和安装边界明确；新增模块导入与安装支持抵消了大部分删行收益。更大幅度删除旧编排需要探针迁移及历史入口退役，本批尚未完成。
