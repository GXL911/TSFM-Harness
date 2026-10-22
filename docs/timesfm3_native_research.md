# 第二原生模型：TimesFM 3 实施与验收

本轮从 A7／Seoul 已验收的 main 继续，先完成第二原生模型，再推进 study 恢复和 ENTSO-E。新 route 为 `timesfm3_native`，原 `timesfm` 的 Transformers 2.5 target-only 行为保留。

## 固定上游与能力

代码来自 [google-research/timesfm](https://github.com/google-research/timesfm/tree/e51928e27119cb17bebc005be2696b75e0a9e688)，安装包版本 3.0.2，源码提交 `e51928e27119cb17bebc005be2696b75e0a9e688`。执行前核验实际安装的 `timesfm3` 40 个 Python 文件：按 LF 规范化后逐文件哈希，再对路径／摘要映射做 canonical SHA256。该指纹为 `2f8ed2082d1572c47561086c8595cdaef470131b555d85eb7c9c2556251883aa`；这是明确的上游跨平台字节策略，harness 自身的 strict source hashes 仍采用原始字节。

checkpoint 为 [google/timesfm-3.0-pytorch](https://huggingface.co/google/timesfm-3.0-pytorch/tree/43046b85ec22d584a13f8098c2ed39c889e129c2)，修订 `43046b85ec22d584a13f8098c2ed39c889e129c2`；权重 1,322,898,824 bytes，SHA256 `a7592b0a8432baee54483254e5647856911ce69e09d09a9bb65904b2d98f17da`；config SHA256 `ff17bbc07b792c5a904cca265b8468579d736a4fe84981da25eb871b0a125bc6`。源代码 Apache-2.0，权重为 TimesFM Non-Commercial License v1.0，本轮使用范围是非商业、非生产研究。权重不在本仓库分发。

| 合同 | 本 route 的处理 |
| --- | --- |
| target | 一个请求组成一个联合多变量组，`[targets,L]`；不把不同 series 的独立请求合并学习 |
| 历史协变量 | `past_only_covariates[past,L]`，不伪造未来值 |
| 历史／未来协变量 | 同一列历史与合法未来拼为 `[known,L+H]`，不含未来目标 |
| 不可见历史 | 先把 mask=false 的值遮蔽为 NaN，再使用上游原生插值；不声称 learned missingness mask |
| static／joint multi-series | 显式拒绝／不支持；联合多目标不等于跨 series 联合推理 |
| point／quantiles | point 是 q0.5 median；只接受 0.1–0.9 九个 deciles，不插值、不裁切轴 |
| 超长 context | 超过 15,360 行直接拒绝，不接受上游静默截断 |
| 执行选项 | CPU、单请求 batch=1、2 torch threads；对称平均=false，正值裁切=false，quantile sort=true，额外 znorm=false，padding=none |

固定来源、mask、有限值与轴均在模型边界核验。保存的 payload 指纹、权重／配置／上游源码指纹与 route 绑定，重放不导入 torch、timesfm3 或 Hugging Face。官方内部为了补齐 patch 的填充不改变对外 H，也不伪造 request 中的 known-future 值。

## 先验证接口，再看真实指标

安装入口为 `python -m pip install ".[timesfm3_native]"`。复现实验环境请使用 Python 3.11 隔离环境，先 `python -m pip install -r constraints/timesfm3_native_cpu.txt`，再安装 harness；实际包版本单独保留，参考文件存在不表示自动完成了环境验收。

`scripts/check_timesfm3_native.py` 固定两个 synthetic 请求：单目标无协变量，以及双目标＋历史／未来协变量＋遮蔽历史。adapter 调用和手工组装的官方直接调用使用同一固定模型实例，对 point 和三个分位点逐元素比较。手工调用不使用 adapter 的 payload／output converter。它只验证接口与实现一致性，不是精度研究，也不能独立证明上游模型实现正确。

```bash
python scripts/check_timesfm3_native.py --output .artifacts/timesfm3-api
python scripts/prepare_timesfm3_studies.py --ett /path/to/ETTh1.csv --seoul /path/to/SeoulBikeData.csv --output .artifacts/timesfm3
tsfm-study --execute-prepared .artifacts/timesfm3/ett --threads 2
tsfm-study --execute-prepared .artifacts/timesfm3/seoul --threads 2
```

两份真实研究计划在查看本模型的 ETT 结果前同时固定：

| 计划 | 固定窗口与信息条件 | 分母 |
| --- | --- | ---: |
| ETT | ETTh1 原有 8 origins，L168／H24；H 与 F 历史相同，F 增加未来 cyclic 日历；三个 deciles，主指标 MAE／RMSE | 16 accuracy cells |
| ETT 独立机制 | 同一个 F origin=12000，7 个请求；采用已有 contract_v2，隐藏值与 point-only 是硬检查，未来敏感性与换序是观察 | 7 probe jobs，不计精度分母 |
| Seoul | 原先的 28 个 formal 日、同一 CSV／T/H/F/O 条件／L168／H24；三条相同基线，仅替换真实模型 | 196 accuracy cells |

Seoul 不新增 pilot，也不依据 ETT 精度挑选日期或表示。已有 Chronos2 结果不能当作全新独立样本。ETT 的 H 包含历史日历，F 把相同日历列提升为 known-future，因此历史逐值和 mask 相同。Seoul 的 F→O 同时改变历史和未来表示，仍不能当作纯未来信息效应。

已有来源及 Chronos2 结果已被检查，模型预训练暴露未知；本轮只作描述性配对比较，不作统计显著性、官方 benchmark 排名或普遍机制结论。精度恶化不会触发改模型／改日期／补救性调参。

## 验收状态

固定源码 `e7d7b6be6b3b14f9d670354f60d19ed89b26e6f6` 下的执行已完成：官方两个 synthetic 对照逐元素一致；ETT 16/16 accuracy 与 7/7 probe，Seoul 196/196。[完整证据](../evidence/timesfm3_native_v1/README.md)保留输入、预测、事件、失败分母、报告与环境，且核心依赖独立重放已通过。159 个源码摘要与执行提交的 Git blob 一致。

H→F 平均 MAE 在 ETT 增加约 0.41%，Seoul 增加约 2.13%。Seoul one-hot 对照方向与此前 Chronos2 不同；不作普遍机制或显著性结论。执行以后补入可选安装 extra、明确 pandas 兼容上界及交付文档／测试，算法、解码实现、窗口和规则保持固定。默认重放允许维护；`--verify-source` 应在执行提交的精确 checkout 进行。最终兼容性与安装验收由 PR CI 检查。

CI 的最新环境装入 pandas 3.1.0 后，ETT 十进制 CSV 默认解码的 float64 尾数发生变化；本地隔离环境复现了同一窗口的 87 个数值差异，虽然 float32 投影相同，canonical request 身份仍不同。显式 `float_precision="high"` 也不能恢复旧身份。因此核心依赖声明为 `pandas>=2.0,<3.1`，不放宽哈希、不重写旧归档、不按新解析值重算历史指标。支持新解码器需要独立的转换版本与历史兼容验收。

study 断点恢复与 ENTSO-E 尚未由本 route 实现；继续按[上一轮的独立验收合同](research_round_a7_seoul.md#5-下一批如何开工和停止)推进。
