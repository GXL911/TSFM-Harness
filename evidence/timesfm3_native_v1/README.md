# 第二原生模型：TimesFM3 真实闭环

固定权重的官方接口对照、ETTh1 的 **16/16 accuracy cells＋7/7 机制请求**、Seoul 的 **196/196 cells** 均完成。Seoul 包含 112 个 TimesFM3 请求与 84 个基线 cells，样本仍是相同的 28 个 origin；系统条件数不是独立样本数。没有失败、丢失或后验窗口替换。

执行源码与两项计划在结果之前固定并推送为 `e7d7b6be6b3b14f9d670354f60d19ed89b26e6f6`。两次真实运行 dirty=false；159 个源码摘要与该提交的 Git blob 全部一致。交付随后在 `pyproject.toml` 补入可选安装 extra 与已验证的 pandas 兼容上界；算法、解码实现、探针规则和研究配置保持执行版本。严格源码字节核验应在上述提交进行；默认语义重放允许合法维护。

## 复核与文件

```bash
python scripts/verify_forecast_study_bundle.py evidence/timesfm3_native_v1/ett.tar.gz
python scripts/verify_forecast_study_bundle.py evidence/timesfm3_native_v1/seoul.tar.gz
python -m pytest -q tests/test_archived_timesfm3.py
```

重放不需要网络、checkpoint、torch、timesfm3 或 Transformers；它重编译保留的 CSV／计划，核验完整分母、durable events、native payload／模型／源码绑定，重新评分和重建报告。它不重新调用模型或独立证明上游实现正确。

| 文件 | 保存事实 |
| --- | --- |
| `official_api.tar.gz` / [official_summary.json](official_summary.json) | 两个 synthetic 请求、原生预测、独立手工组装的官方调用输出，point 与三个分位点逐元素一致 |
| `ett.tar.gz` / [ett_report.md](ett_report.md) / [ett_report.json](ett_report.json) | 8 个 origin，同历史 H/F 条件，精度与独立机制证据 |
| `seoul.tar.gz` / [seoul_report.md](seoul_report.md) / [seoul_report.json](seoul_report.json) | 相同 28 天、T/H/F/O 条件与三条基线 |
| [summary.json](summary.json) | 精简指标、配对差和同窗口的描述性模型对照 |
| [preregistration.json](preregistration.json) | 两项计划同时冻结，无 ETT 精度门槛或窗口救援 |
| [environment.json](environment.json) / [verification.json](verification.json) | 实际版本、执行提交、严格源码与 Git blob 核验、传输及交付来源说明 |

报告副本保留归档原始字节和换行；`SHA256SUMS` 覆盖全部交付文件。权重不在仓库分发。

## 实际结果

| 数据／模型 | T MAE | H MAE | F MAE | O MAE |
| --- | ---: | ---: | ---: | ---: |
| ETTh1 / TimesFM3 | — | 1.412205 | 1.418003 | — |
| Seoul / TimesFM3 | 112.8008 | 130.9268 | 133.7120 | 147.9854 |
| Seoul / 先前 Chronos2 | 85.4020 | 101.2287 | 110.7230 | 103.3295 |

ETTh1 H→F 平均 MAE 增加约 **0.41%**，8 个窗口中 5 改善／3 恶化；Seoul 增加约 **2.13%**，28 天中 15 改善／13 恶化。改善窗口略多不代表平均误差下降。对应 micro RMSE：ETT H/F 1.854207／1.855882，Seoul T/H/F/O 205.8745／249.7998／254.4414／262.2206。

H/F 历史值与 mask 相同。Seoul F→O 同时改变历史与未来表示，TimesFM3 MAE 增加 14.2734；先前 Chronos2 的总体方向相反。这支持研究模型与表示的交互，不能归因为 one-hot、更多信息或某个普遍机制。这里的模型相对分数不是官方排行榜或独立泛化证明。

官方对照覆盖单目标，以及双目标＋past-only／past-future 协变量和遮蔽值；两条调用共用同一固定模型实例，手工调用不依赖 adapter 的转换函数。真实 ETT 的 contract_v2 硬检查通过：隐藏有限值先遮蔽为 NaN 后不影响输出，point-only 轴为空。未来扰动最大 point 变化 0.1871986，目标换序最大差 5.722e-6，在声明容差内；两者是观察，不是精度收益或普遍等变性要求。

NaN 由官方 forecaster 插值，不是 learned missingness mask；联合多目标不等于跨 series 联合推理。static features 与 joint multi-series 仍不支持。只接受九个 deciles；point 明确为 q0.5 median，不是期望值。

## 来源与边界

代码固定 [上游提交](https://github.com/google-research/timesfm/tree/e51928e27119cb17bebc005be2696b75e0a9e688)，实际 TimesFM distribution 3.0.2；权重固定 [HF 修订](https://huggingface.co/google/timesfm-3.0-pytorch/tree/43046b85ec22d584a13f8098c2ed39c889e129c2)。源码／config／权重 SHA256 与选项见[实施说明](../../docs/timesfm3_native_research.md)。代码 Apache-2.0，权重为 TimesFM Non-Commercial License v1.0；本轮为非商业、非生产研究。

完整文件下载曾停滞，随后对同一固定文件分段传输；完整 1,322,898,824 bytes 的 SHA256 与官方 LFS 一致，`hf cache verify` 检查 5/5 文件，加载时再次核验权重与 config。传输诊断不属于预测失败或精度负结果。环境为 Python 3.11.15、torch 2.11.0 CPU、NumPy 2.4.4、pandas 3.0.2、HF Hub 1.12.0、safetensors 0.7.0；harness 经 PYTHONPATH 从固定 checkout 执行。

已有来源与 Chronos2 结果此前被检查，预训练暴露未知；本轮没有独立新数据总体、显著性检验、训练基线、GPU 验收、study 续跑或 ENTSO-E 实验。结果支持这条 native route 与明确条件的闭环，不能推导所有模型能力均已核验。
