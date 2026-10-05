# 研究入口的维护边界

本批重构处理重复技术实现、研究入口职责混杂和安装布局故障。任务、请求、执行事件、预测、评分、实验身份仍由原来的核心模块负责；公开 `prepare_study`、`run_study`、`verify_study` 和历史结果格式继续兼容。

## 修改应该放在哪里

| 需求 | 维护位置 | 边界 |
| --- | --- | --- |
| 数据配方、配置字段、任务和配对合法性 | `study/config.py` | 编译不加载模型，计划先固定全部案例 |
| 留存输入、冻结计划、从数据重建身份 | `study/frozen.py` | 使用原来的任务、请求和计划身份 |
| checkout / 安装包来源与环境记录 | `study/provenance.py` | 记录实际存在的源码；不把 lock 摘要当作环境验收 |
| 文件布局、JSON 写入、完整文件清单 | `study/artifacts.py` | 委托共享编码和原子 IO，不定义新的语义身份 |
| 会话、逐案例执行与结果留存 | `study/execution.py` | 调用既有 coordinator、provider 和各自的 store |
| 独立重放、重新评分、分母和报告核验 | `study/replay.py` | 从保留事实重建结果，无需加载模型 |
| 汇总和报告 | `study/report.py` | micro / macro 分开，失败与缺席继续计入分母 |
| 用户命令行 | `study/cli.py` | wheel 的 `tsfm-study` 与 checkout 脚本共用实现 |
| 归档、官方对照 | `study/bundle.py` / `study/fev.py` | 使用 frozen reader 和 replay，不依赖 runner 的私有实现 |

`study/runner.py` 保留为三个公开函数的兼容导入。新增编排逻辑放到对应职责模块。需要增加模型能力时修改 adapter；需要增加评分语义时修改 evaluation，不在 study 中复制。

## 如何控制重复

相同 JSON 字节规则交给 `_internal/canonical.py`；特定领域的参数规范化和异常信息留在原来的所有者中。无需转发的私有 helper 通过导入别名保留名称。文件原子替换交给 `_internal/durable_io.py`；runtime 仍保留历史事件的缩进和换行，worker 和 study 也保留各自的换行规则。

不要为了减少文件数把 task、request、forecast、metric 和 experiment 合为一个对象；也不要为了统一写法将三个 store 改成通用基类。它们持久化的事实不同。精简针对相同机制和重复编排，保留有用的职责分工。

旧 `diagnostics/chronos2_native_ett.py` 保留历史 v1 格式、执行入口和机制探针。新研究统一进入可配置 study；本批没有把旧归档转换为新格式，也没有声称已经删除旧编排。后续迁移探针时，应先抽出其请求转换和检验函数，再在 study 上调用；历史 reader 和历史报告不能被新格式覆盖。

## 兼容性验收

- `test_identity_compatibility.py`、`test_compression_closure.py` 固定历史身份与预测字节；`test_canonical_compatibility.py` 额外固定 Unicode、数值编码、异常与 NumPy 参数规范化。
- `test_study_workflow.py` 核验冻结、会话复用、缺席概率指标、执行/评分失败、完整分母和篡改拒绝。
- `test_archived_research_study.py` 重放既有 144 案例成功归档和 112 失败 / 32 成功归档，重新核对原始请求、预测、指标和报告；不导入模型后端。
- `test_study_installation.py` 在没有 checkout 文件的安装布局中执行 API / CLI，并检验修改源码后严格核验拒绝、默认语义重放仍可进行。
- `test_study_artifact_io.py` 注入原子发布失败，验证旧文件字节保留、临时文件清理以及 writer 各自的换行契约。
- `test_persistent_subprocess_provider.py`、runtime / evaluation / benchmark store 测试核验持久化与执行边界。

重构会改变当前源码摘要。默认历史重放仍须通过；`--verify-source` 应在归档记录的原执行源码与布局上通过，在这次新源码上拒绝旧归档是正确行为。不得重新生成历史证据去掩盖差异。

安装式验收需要实际构建 wheel，在仓库之外安装，再运行 `tsfm-study`、严格源码重放和 archive / verify。复制包的回归测试保护路径边界，不能代替 wheel 的发布验证。本批实际 wheel 验证只使用经典基线；真实 Chronos2 的历史预测通过归档重放核验，没有重新推理。

这些检查不改变 A7 / G4 人工接纳状态，也不扩大真实研究的数据覆盖。训练路径、官方 benchmark 数据任务、断点续跑和多进程研究编排仍不在本批范围。

## 本批验证记录（2026-10-05）

仅核心依赖环境全套测试 **468 通过、1 个可选 FEV 测试跳过**；既有锁定 CPU / FEV 环境全套测试 **469 通过**。Ruff 与 `git diff --check` 通过。上述结果是本地执行，不代表堆叠 PR 的托管 CI 已运行。

旧 native v1 bundle 的 898 个清单载荷、两个各 48 案例的运行均通过独立核验，48 对重复预测仍逐字节一致。新 study 的成功归档和首次失败归档通过全套测试内的独立核验，分别保持 144 成功、112 失败 / 32 成功。没有改写归档、已有报告或预测，也没有重新运行 Chronos2。

构建并在仓库外安装实际 wheel 后，最小配置完成 4 个经典基线预测、报告、严格源码核验及 archive / verify；运行不需要 checkout 脚本或 CPU lock，未导入 Torch、Chronos、Transformers、FEV。该安装 smoke 使用人工数据，验证使用路径，不是新增真实研究证据。

按 `src/` 与 `scripts/` 的全部 Python 文本行计，生产代码由 **21,678 行变为 21,651 行，净减少 27 行**；新增回归测试另计。`runner.py` 的 512 行被分离到职责模块，剩余 10 行是兼容入口，不能算作删除了 502 行逻辑。本批的主要收益是九处编码规则委托共享实现、原子 IO 复用、职责和安装边界明确；新增模块导入与安装支持抵消了大部分删行收益。更大幅度删除旧编排需要探针迁移及历史入口退役，本批尚未完成。
