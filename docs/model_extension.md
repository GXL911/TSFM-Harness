# 模型 route 的扩展与证据边界

当前有三个经典基线与六个模型 route。统一注册入口是
[`adapters/routes.py`](../src/tsfm_lab/adapters/routes.py)：每个 route 声明 adapter
模块／类、能力 profile、需要记录的包、参考约束文件和可选的保存证据 verifier。
导入这份目录不会导入 Torch、Transformers 或 checkpoint。

`core/registry.py` 的 `FORECASTER_REGISTRY` 与 `adapters/capabilities.py` 的
`REGISTERED_ADAPTER_CAPABILITIES` 从同一目录派生，原导入名称继续兼容。
它们是启动时生成的兼容视图；不要通过修改其中一个字典实现动态注册。
模型专属 verifier 也在同一目录声明，通用 replay 不增加模型名称分支。

## 扩模型时修改什么

1. 在 adapter 附近实现后端投影、结果语义和可选证据 verifier。准确保存 point 的来源、分位点与特征名。
2. 在 capabilities 中选择或新增准确的能力 profile，在 routes 中增加一条描述。`unverified` 必须继续拒绝默认执行；上游宣称支持不等于本 route 已验证。
3. 在 constraints 中保存后端参考配置，在 pyproject 中声明安装入口。补充真实环境 checker 和 smoke；包名注册不能代替专属兼容性检查。
4. 先用核心测试确认合法请求、错误拒绝、mask／维度、缓存复用和重放；再在隔离环境中核验固定版本与 checkpoint。
5. 同一个 study 完成真实材料、明确预算和配对研究；保留失败与负结果后，再讨论扩大能力声明。

当前 `ForecastAdapterSession` 已以 `forecast_request` 为执行入口，先验证能力，再 load，保留模型可见请求不可变与结果轴对齐。`BaseZeroShotForecaster` 提供严格矩阵兼容投影；`chronos2_direct` 与 `timesfm3_native` 覆盖原生请求入口。只有目标历史能无损投影时才能进入矩阵接口。

第二原生模型 [TimesFM3 已有真实执行与官方对照](timesfm3_native_research.md)，使用现有 request／session／route／verifier 扩展点，没有新建 adapter 基类或改变通用预测签名。新 route 的 mask 是遮蔽后交给官方 NaN 插值，不是 learned missingness mask；旧 `timesfm` 的 2.5 接口保留。
后续模型仍应先冻结真实请求及后端所需输入，再决定现有接口缺少什么。
验收需要证明多目标／协变量／mask 中**实际使用的条件**，不能拿 target-only smoke
替代丰富请求研究，也不能把多个独立系列的循环等同于联合多系列推理。

## 执行环境怎样记录

新 study 的 `run.json.repository.model_routes` 按实际计划的 route 记录：

- 完整 model route、adapter 类和能力 profile；
- 对应后端的已安装 distribution 版本，缺席为 null；例如 Moirai2 记录 uni2ts／gluonts，Toto2 记录 toto-2；
- 参考 constraints 文件的摘要；安装 wheel 不含这些文件时为 null。

顶层 packages 保留兼容记录并补充实际 route 的包；checkout 的源码摘要包含所有
constraints 文本。`reference_profiles` 表示“可见的参考文件”，**不表示本环境实际按它安装，
也不表示依赖解析、GPU、checkpoint 或该请求已经验证**。安装 wheel 后仍可运行基线和重放；
不会为了计算来源摘要要求 checkout 文件存在。安装、导入和真实推理验收仍见
[环境说明](envs.md)及[真实后端验证](REAL_BACKEND_VERIFICATION.md)。

## 机制规则需要在推理前固定

每套机制请求仍有七个独立 cells，精度分母不变。probe 的可选 `check_policy` 支持：

| 规则 | `strict_v1`（省略时的兼容默认） | `contract_v2`（新研究建议明确选择） |
| --- | --- | --- |
| 被 mask 的隐藏有限值与 NaN | 点预测／分位点严格相等；存在后端输入摘要时也相等 | 相同要求 |
| point-only | 空分位点轴合法 | 相同要求 |
| 扰动未来输入 | 点预测变化必须大于 1e-6 | 保存变化量及是否超过阈值，作为观察 |
| 目标顺序互换 | 点预测与分位点必须在 rtol/atol=1e-5 内等价 | 保存差异与是否等价，作为观察 |

例如在既有 probe 配置中增加 `"check_policy": "contract_v2"`，使用全新输出目录。
这会生成 schema 2 的 suite 身份，并把规则和阈值冻结到计划摘要。未知策略拒绝编译。
旧配置生成的 suite 身份、规则、评分与报告保持原样；历史 v1 不自动升级。

v2 的 `passed` 只说明两项接口要求通过；未来敏感性或换序等价观察可以为 false。
这不是精度收益或普遍机制证据。所有输出、失败和观察都由 replay 重新核验。
修改保存的观察或策略不能靠重写 manifest 绕过语义检查。

第二模型是否应该满足换序等价，必须结合其输入语义提出研究假设；不要在看到输出后
改策略使结果通过。重新选择策略属于新冻结研究，旧研究保留。
