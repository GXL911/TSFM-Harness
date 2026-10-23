# ENTSO-E 两区价格研究

使用已独立提取的 `entsoe-dayahead-collector/entsoe_data.py` 创建认证客户端，新增严格研究入口保留原始 XML、查询参数与下载时间。原采集包仍可独立使用和扩展到 38 区；两区研究不会自动将其所有区域和产品标为已验证。

本研究使用 **SDAC**。DE-LU 请求显式指定 `classificationSequence_AttributeInstanceComponent.position=1`，与原采集包使用的 entsoe-py 0.8.1 PandasClient 一致；FR 的主序列通常不带该字段。原始 XML 接入口初版漏传此参数，实际 DE-LU 响应同时包含 31 天 sequence 1 和 31 天 sequence 2，因重复区间被拒绝。它们是不同拍卖，不能去重、求均值或用 sequence 2 补缺。修复在模型推理前完成，月份、区域、窗口、模型与信息条件不变；旧 mixed 响应和拒绝事实保留。旧协议目录不覆盖，使用新的 SDAC 输出目录。

依据：[上游客户端的 SDAC 选择](https://github.com/EnergieID/entsoe-py/blob/master/entsoe/entsoe.py)、[EXAA sequence 2 的监管机构说明](https://www.e-control.at/strom/auffangversorgung)。

```powershell
tsfm-entsoe --plan --output .artifacts/entsoe
tsfm-entsoe --download --output .artifacts/entsoe --collector C:/path/to/entsoe_data.py --token-file D:/path/to/api_key.txt
tsfm-study --explain .artifacts/entsoe/study_config.json
tsfm-study --execute-prepared .artifacts/entsoe/study --threads 2
tsfm-study --resume .artifacts/entsoe/study --threads 2
tsfm-study --inspect .artifacts/entsoe/study
tsfm-entsoe --verify-evidence evidence/research_study_entsoe
```

下载用独立采集包已有环境（含 `entsoe-py==0.8.1`），推理用 Chronos2 环境；二者都安装 harness，或从 checkout 设置 `PYTHONPATH=src`。也支持环境变量 `ENTSOE_API_TOKEN`／`ENTSOE_API_KEY`／`ENTSOE_TOKEN`。凭据文件仅按 Python 字面赋值读取，不执行、不复制。没有认证时 `--plan` 可独立运行；已有 XML 时 `--prepare` 完全离线重建。

固定 DE_LU、FR，Europe/Berlin 2025 年 10 月（UTC 左闭右开区间由 protocol.json 明确记录），每区预期 2,980 个原生 15 分钟 interval，合计 745 个物理小时。10 月 26 日应有 100 个 interval。XML 的 A01 每个 slot 必须显式存在；A03 按官方恒定区块语义解码，不跨 Period 填补缺口。检查货币 EUR、单位 MWH、区域、真实分辨率、时间边界、重复、缺失、非有限值。任何失败停止准入，不插值、不替换月份或区域。

`raw/` 保存 XML 原文；`downloads.json` 只保存公开查询和每个响应的一份完整性摘要。`tables/` 保存原生价格与独立完整四点小时均值，以及从 Europe/Berlin 时间确定的日历；`quality.json` 包含覆盖、DST、负价、被小时均值隐藏的负价及聚合损失。之后由原有 prepare 负责研究输入身份，不再增加独立 CSV 摘要清单。

窗口预先固定为 10 月 24–30 日当地午夜，各预测后续 **24 个物理小时**；夏令时切换当天不称为完整 25 小时交付日。历史 168 物理小时。三条基线仅用价格历史；Chronos2 H/F 使用相同历史日历，F 增加未来确定性日历。两区、两种频率共 **140 cells：84 基线＋56 真实模型请求**，MAE/RMSE 按区域和频率分别报告。不同频率不直接合并 MAE；H→F 的逐窗差与完整失败分母保留。负结果不阻止交付。

当前下载是历史最新修订价格，不能证明每个数值在历史 auction cutoff 前可得；这里是有明确边界的回顾性预测研究。负荷、风光、相邻区同期价格均不进入模型，直到取得历史发布版本证据。一个月七个 origins、未知预训练暴露不支持普遍机制或统计显著性结论。

2026-10-23 的[实际研究与完整证据](../evidence/research_study_entsoe/README.md)已完成两区准入和 140/140 案例。`--verify-evidence` 从保留 XML 重建数据、比对研究输入并独立重放分数，不下载、不加载模型；执行源、SDAC 修复与原始混合响应拒绝事实一并保留。它不要求安装采集包，不增加另一套全文件摘要清单。

官方依据：[认证](https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188-How-to-get-security-token)、[响应完整日边界](https://transparencyplatform.zendesk.com/hc/en-us/articles/12786337292180-Response-Time-Period-2)、[区域代码](https://transparencyplatform.zendesk.com/hc/en-us/articles/15885757676308-Area-List-with-Energy-Identification-Code-EIC)、[A01/A03 语义](https://transparencyplatform.zendesk.com/hc/en-us/articles/30262342482961-CurveType-A01-vs-CurveType-A03)。
