# 两区真实 ENTSO-E SDAC 研究

2026-10-23 实际恢复下载与执行。**140/140 evaluated，0 execution/scoring failures**：84 个经典基线、56 个 Chronos2 请求。完整原始 XML、研究输入、逐例预测、评分、环境与失败事实均已保存；[完整报告](report.md)保留 MAE/RMSE、micro/window-macro、全部配对与成本。

```bash
tsfm-entsoe --verify-evidence evidence/research_study_entsoe
```

此入口无需 token、网络、entsoe-py 或模型：核对原始响应、重新解码 SDAC 与小时视图、比对研究输入，再独立重放原研究请求与评分。原始响应摘要只存于采集 receipt，不增加另一套 SHA256SUMS 或全仓源码哈希；研究沿用自己的完整性 manifest。CSV 数值重建允许价格 1e-12、日历 5e-15 的绝对浮点舍入差；已保存请求、真值、预测和分数仍作原有精确核验，未放松研究身份。

## 数据与采集修复

两区均为 Europe/Berlin **2025 年 10 月**，各 2,980 个真实 PT15M interval／745 个物理小时；10 月 26 日各 100 点，缺口与重复为零。全部零价和负价保留。原始 A03 是按官方恒定区块语义解码，没有填补缺失 Period。两区原生 UTC 时间轴和全部价格值，与安装的 entsoe-py 0.8.1 解析器逐点完全一致；比较记录位于 collection 归档中。

| 全月指标 | DE-LU | FR |
| --- | ---: | ---: |
| 原生负价 interval | 199 | 63 |
| 被完整四点小时均值隐藏的负价 interval | 16 | 10 |
| 原生值与对应小时均值的平均绝对差，EUR/MWh | 9.4206 | 8.0386 |

最初的 [599 平台故障](../entsoe_two_zone_v1/README.md)保留为历史记录。本轮重试先取得 FR；DE-LU 随后返回了各 31 天的两套拍卖序列，原准入正确拒绝重复区间。查明 XML 接入口漏传原独立采集包已有的 SDAC `sequence=1` 参数。修复与新增断言在模型推理前提交，原 mixed 响应及零模型调用的拒绝记录保存在 `mixed_capture.tar.gz`，不会去重、求均值或以 sequence 2 补缺。

SDAC 的选择沿用[上游客户端](https://github.com/EnergieID/entsoe-py/blob/master/entsoe/entsoe.py)；[监管机构](https://www.e-control.at/strom/auffangversorgung)另将 EXAA 10:15 拍卖标为 sequence 2。明确 SDAC 的新协议使用新目录，旧协议和拒绝材料不覆盖。月份、区域、窗口、模型和信息条件没有改变，也没有依据模型分数选择数据。

## 同历史下增加未来日历的结果

各区均固定 10 月 24–30 日当地午夜的 7 个 origins；历史 168 物理小时，预测后续 24 物理小时。H/F 使用相同目标和历史日历，F 增加确定性未来日历。真实 checkpoint 与 CPU 环境在研究 run.json 和预测证据中记录。执行源为 `1f50f1071dee0b395b0c602c1272b84e83a653a3`；之后仅增加证据打包、重放入口和报告。

| 区域／视图 | H MAE | F MAE | F 相对 H | F 逐窗胜／负 |
| --- | ---: | ---: | ---: | ---: |
| DE-LU 原生 15min | 25.2757 | 27.2318 | +7.74% | 2／5 |
| DE-LU 小时 | 26.1392 | 28.4125 | +8.70% | 3／4 |
| FR 原生 15min | 19.6291 | 19.2981 | -1.69% | 4／3 |
| FR 小时 | 20.7464 | 19.7818 | -4.65% | 3／4 |

正值表示 MAE 恶化。DE-LU 两视图恶化、FR 两视图改善，不能概括为“未来信息必然更准”。RMSE 的 micro 与逐窗 macro 也可能方向不同，完整报告保留两者。不同频率的 MAE 不合并、不直接解释为聚合带来的预测能力增益；序列长度、步数和目标分辨率同时改变。

## 解释边界

这是历史最新修订价格的回顾性条件比较。origin 标识交付窗口起点，没有实现 D-1 12:00 的历史 publication-vintage 合同，不能称为真实 auction-cutoff 回测、上线策略或收益证据。未来负荷／风光、邻区同期价均未进入模型。夏令时当日的 24 物理小时窗口不是完整 25 小时交付日。一个月、每组 7 个 origins、未知预训练暴露，不支持统计显著性或普遍机制结论。
