# 统一研究入口的真实机制迁移验收

执行源码：[`5ab5982491d575e7b8a9d21da43e82f3a2c4fd4a`](https://github.com/GXL911/TSFM-Harness/commit/5ab5982491d575e7b8a9d21da43e82f3a2c4fd4a)。配置：[ett_mechanism_probes_v1.json](../../examples/studies/ett_mechanism_probes_v1.json)。固定 ETTh1 数据、origin=12000、context=168、horizon=24；固定 `amazon/chronos-2` revision `29ec3766d36d6f73f0696f85560a422f50e8498c`，CPU 两线程。模型权重 SHA256 与原归档相同，67 个锁定依赖版本逐项核对通过。

这是一次真实推理与独立重放验证，不是新的精度增益研究。只有 **1 个精度案例** 和 **7 个单独冻结的机制案例**，均成功。机制案例没有评分真值，不进入精度或配对统计分母。它们复用精度案例加载的模型会话，七次均为 cache hit。

| 检验 | 实际结果 |
| --- | --- |
| 未来输入扰动 | 最大点预测变化 0.39909839630127，超过声明阈值 1e-6 |
| 隐藏值不变性 | NaN 与隐藏有限值请求的 backend input 摘要、点预测和分位预测完全一致 |
| point-only | 空分位输出轴合法 |
| 目标列置换 | 还原列序后最大点预测差 2.86102294921875e-06；点/分位均通过 rtol=atol=1e-5 |

同一批保存结果进入 FEV 0.10.0 / datasets 4.4.1 的官方 Task/window/summary：1 个普通预测，MAE/RMSE/WQL 与内部 window-macro 最大差异为 0。机制请求不进入官方精度对照。该检查仍不是官方 benchmark 数据总体验收。

与旧 144 案例归档中相同模型可见窗口的 backend input 摘要一致，但**重新推理没有逐位相同**：点预测最大差 9.5367431640625e-07、分位最大差 3.814697265625e-06；分别约 9.54e-7 与 3.81e-6。完整指标差值保存在 verification.json。两者在已声明机制容差内，此处不归因于特定数值机制，也不宣称新预测逐字节复制旧预测。旧归档、预测和报告未改写，原始预测重新评分与报告重建仍完全通过。

[study.tar.gz](study.tar.gz) 包含保留的原始 CSV、冻结任务/请求/路由/job 身份、事件、预测、指标、精度与机制结果及报告，共 87 个文件。SHA256：`7c22d797b48a62061fdf99b73dfdfd27f4e8511817a06e93800a91195a6d1c34`。权重不包含在数据包中。

```bash
python scripts/verify_forecast_study_bundle.py evidence/unified_mechanism_v1/study.tar.gz --verify-source
# 只在上述锁定 FEV 环境中添加官方对照：
python scripts/verify_forecast_study_bundle.py evidence/unified_mechanism_v1/study.tar.gz --verify-source --official-fev
```

核心依赖即可重放，无需 Torch、Chronos、Transformers、FEV、模型缓存或网络。严格源码核验要求当前 package/scripts/配置字节与记录相同。默认语义核验仍可跨维护版本检查保存事实。

[report.md](report.md)、[report.json](report.json)、[verification.json](verification.json) 分别保留自动报告、全部结果和环境/权重/官方对照/历史窗口差值。单窗口不能支持跨领域结论；静态特征、联合多系列推理、训练路径和官方数据总体仍未覆盖。未改变 A7/G4 人工接纳状态。
