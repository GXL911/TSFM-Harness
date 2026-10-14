# Chronos2 请求原生适配器：真实数据闭环与复核报告

本次在 G4 分支上补上了第一条真实请求原生模型路径。`chronos2_direct` 现在消费目标、历史协变量、已知未来协变量和历史可见性掩码，并通过现有执行、预测产物、评分和 benchmark evidence 链路留下可重放的结果。

固定的真实 `amazon/chronos-2` checkpoint 在 ETTh1 上完成了 **48/48 个计划案例，失败 0 个**；另一次独立进程复跑的 48 份预测产物逐字节一致。两次运行各自通过 7 个真实模型机制探针，完整归档通过事件到评分的交叉核验。

这证明了真实模型的信息消费和证据闭环。它没有证明“更多协变量一定更准”：本子集上，日历未来变量使配对 MAE 变差。实验只覆盖一个数据集、一个 checkpoint 和八个固定窗口，属于有界机制研究，不能代替正式 ETT、FEV 或 GIFT-Eval benchmark。

## 1. 实际完成的代码改动

| 边界 | 实现与意义 |
|---|---|
| 原生模型输入 | 单个 Chronos2 dictionary group；目标是 `[F,L]`，历史变量按名称进入 `past_covariates`，未来已知变量按名称进入 `future_covariates`。`cross_learning=False`，当前请求只含一个系列身份。 |
| 可见性 | `history_available=False` 的值转为 backend 原生 `NaN`。隐藏单元即使残留有限数值也不会进入推理。合法可见值必须能转换为有限 float32。 |
| 输入角色 | 历史测量只提供到 origin 之前；未来日历仅由时间戳生成。未来 OT 和未来测量不进入请求。静态特征、联合多系列请求继续拒绝。 |
| 结果契约 | 原生结果的 horizon、目标列身份与顺序、分位点必须与请求严格一致。只在明确的旧矩阵位置接口处恢复列名，不覆盖原生错误列名。 |
| 请求身份 | job 和 adapter session 持有自己的请求副本；执行前后核验排程身份，检测 adapter 在 preflight 或推理中改变请求。 |
| 模型身份 | `model_id` 和固定 revision 实际传入 loader，核验 resolved revision；checkpoint 权重校验 SHA256。拒绝静默截短 context 和超出 checkpoint 范围的分位点请求。 |
| 点预测含义 | 固定 Chronos2 包中名为 `mean` 的返回值实际是中位数，保存为 `point_kind=q0.5_median`。不把它命名为期望值。 |
| 完整执行 | 沿用 request plan、benchmark plan、共享 adapter session、FileRunStore 和 FileEvaluationStore；成功提交全部案例后写入 `run_completed`，失败案例仍留在计划分母内。 |
| 独立重放 | 从保存的请求、任务定义、预测原始字节、target、指标记录重建身份和评分，再核对原生输入摘要、执行事件与持久化产物。 |

另外修正了 Chronos2 AutoGluon 路径的模型身份转发：`model_id` 现在进入实际 `fit` 的 `Chronos2.model_path`。这一项通过接口契约测试，本次没有运行真实 AutoGluon 后端，不能把 direct 路径的证据移植给它。

## 2. 固定来源与实验设计

| 项目 | 固定值 |
|---|---|
| 模型 | `amazon/chronos-2` |
| checkpoint revision | `29ec3766d36d6f73f0696f85560a422f50e8498c` |
| 权重 SHA256 | `ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42` |
| 数据来源 | [zhouhaoyi/ETDataset](https://github.com/zhouhaoyi/ETDataset/tree/1d16c8f4f943005d613b5bc962e9eeb06058cf07/ETT-small) 的 `ETTh1.csv` |
| 数据 revision | `1d16c8f4f943005d613b5bc962e9eeb06058cf07` |
| CSV SHA256 | `f18de3ad269cef59bb07b5438d79bb3042d3be49bdeecf01c1cd6d29695ee066` |
| 运行源码 | `742ae176ad6f7a54997ee0aa7b985e300afda075`；每个运行还保存全部运行源码与约束文件的 SHA256 |
| 环境 | 新建 Python 3.12 环境；[67 个精确依赖版本](../constraints/chronos2_native_cpu.txt)，包括 Chronos 2.2.2、Torch 2.12.0+cpu、Transformers 4.57.6、FEV 0.10.0 |
| 设备与数值 | CPU、float32 模型推理、2 threads、seed 0；评分使用保存数组和评分核 |
| 预测目标 | `OT` |
| 窗口 | context 168 小时、horizon 24 小时、分位点 0.1/0.5/0.9 |
| 八个 origin | CSV 零起始 target index：12000、12600、13200、13800、14400、15000、15600、16200 |
| 学习预算 | 无训练、无微调、无调参；不依据这八个窗口调整输入设计 |

编译时校验了完整 CSV 的唯一连续小时网格。源数据时间戳没有时区声明，按源文件的 naive timestamp 使用，不宣称是 UTC 或电力市场交付日。窗口不重叠，每组有 192 个被评分的目标值。

源码从 GitHub 逐文件恢复成可执行 checkout，因此归档中诚实记录了本地 snapshot commit 和远端 `published_source_commit` 两个字段；本地 snapshot commit 不等于远端 Git 历史 commit。恢复时 251/251 文件的 Git blob 相符，运行源码另有逐文件 SHA256，两个正式运行的工作树均为 clean。

### 信息集配对

| arm | 历史输入 | 未来输入 |
|---|---|---|
| `target_only` | OT | 无 |
| `past_measurements` | OT + HUFL/HULL/MUFL/MULL/LUFL/LULL | 无 |
| `calendar_history_only` | 上述输入 + hour/weekday 的 sin/cos | 无 |
| `calendar_future_known` | 与上一组完全相同的历史及可见性掩码 | 未来 24 小时的四个日历变量 |

最后两组的历史数值、mask、origin、目标真值逐元素一致，唯一增加的是已知未来日历信息及相应变量角色。六个测量变量在所有组里均不会被当作已知未来量。

四组 Chronos2 × 八窗口 = 32 个计划案例；另外两个 target-only 经典基线 × 八窗口 = 16 个案例。基线有独立计划，避免把不支持丰富信息的路由静默排除。完整计划在模型执行前保存，失败不从分母中删除。不同信息集属于不同任务，不能把这张消融表宣传为同信息条件下的模型排行榜。

## 3. 真实结果，包括负结果

指标越低越好。以下值从 primary 运行的原始指标记录归约，完整精度与窗口级配对差异见 [summary.json](../evidence/native_chronos2_etth1/summary.json)。

| 方法 / 信息集 | MAE | pooled RMSE | WQL | 成功窗口 |
|---|---:|---:|---:|---:|
| Chronos2 target-only | 1.266476 | 1.691793 | 0.170433 | 8/8 |
| Chronos2 历史测量 | 1.264156 | 1.650216 | 0.160066 | 8/8 |
| Chronos2 历史测量 + 历史日历 | 1.320810 | 1.709174 | 0.175232 | 8/8 |
| Chronos2 同历史 + 已知未来日历 | 1.388521 | 1.816132 | 0.188243 | 8/8 |
| last_value | 1.271542 | 1.694440 | 0.190071 | 8/8 |
| seasonal_naive，period=24 | 2.043359 | 2.465861 | 0.280079 | 8/8 |

历史测量相对 target-only 的 MAE 只改善约 **0.18%**，八窗口中四个改善，不支持显著增益的结论。增加历史日历后 MAE 变差。保持完全相同的历史，再开放未来日历，MAE 从 1.320810 上升到 1.388521，约 **恶化 5.13%**，八窗口中仍有四个改善。

未来日历配对的 MAE 差异（右减左）中，origin 13800 为 **+0.595195**，是总体退化的主要贡献窗口。这个窗口保留在分母和归档里。八个配对差异整体均值为 +0.067711，不能只展示四个改善窗口，也不能由此推出日历变量在别的数据、context 或模型上普遍无效。

last_value 的点预测为最后观测，seasonal_naive 为季节滞后观测；两者的概率输出来自历史经验残差，并非 TSFM 的原生分布。Chronos2 的点预测是 q0.5 中位数。这些点源和不确定性来源均保存在产物里。

CPU warm session 的案例耗时中位数约为：target-only 0.078 秒、历史测量 0.230 秒、历史日历 0.334 秒、未来日历 0.289 秒；两个经典基线约 0.0015–0.0017 秒。冷加载案例单独标记，session 复用成本与机器条件保留在 summary。它们是本机执行观测，不能当作 GPU 吞吐或跨机器性能结论。

## 4. 真实机制探针

探针同样调用真实 checkpoint，但不计入八个合法窗口的准确率，也不作为新的真实数据案例。每个探针保存自己的任务契约、请求、原生输入和预测产物。

| 探针 | 真实观察 | 能支持的结论 |
|---|---|---|
| 正常未来日历 / 反事实未来日历 | 只将未来日历循环移动 12 个位置，点预测最大变化 `0.3990983963` | 此路径实际使用未来输入；不能由敏感性推出准确率改善。反事实任务使用独立 data revision，不冒充真实日历。 |
| HUFL 最后 24 步不可见 | 隐藏单元分别存为 NaN 和 `1e9`，原生输入 digest、point、quantiles 全部一致 | 掩码隐藏值没有泄漏到模型输入。 |
| point-only | 空分位点请求返回 quantiles shape `(0,24,1)` | 固定包/checkpoint 的这一条真实路径支持仅点预测。 |
| OT/HUFL 联合目标列置换 | 对应反向排列后的点预测最大差异 `2.8610e-6`，point/quantiles 均通过 `rtol=atol=1e-5` 对照 | 检查目标身份与输出轴映射；不是严格逐位排列不变性，也不是联合多系列验证。 |

两个目标作为同一 dictionary group 进入模型，并保留 learned-joint 语义。这里的多个目标属于一个系列请求；跨不同 `series_key` 的联合上下文仍未实现。

## 5. 官方 scorer 差分与边界

真实预测分别进入内部评分核与安装的 **FEV 0.10.0 官方 MAE、RMSE、WQL**。记录了官方 `metrics.py` 的源码 SHA256，重放时要求版本和该文件 digest 相符。

数组轴显式转换：内部 point `[H,F]` 对应 FEV `[N,H,D]`；内部 quantiles `[Q,H,F]` 对应 FEV `[N,H,D,Q]`。检查覆盖每个案例，以及每组八窗口堆叠后的 pooled 数组；最大绝对差异 **2.220446049250313e-16**。

归约定义也保存下来：MAE 对目标误差取平均；RMSE 对全部平方误差求平均后开根号；mean pinball 对三个分位点和目标单元求平均；WQL 对每个分位点的 pinball 总和做 `2 × loss / sum(abs(target))`，再平均分位点。WQL 使用合并后的绝对目标归一化，不能用逐窗口 WQL 的简单平均替代。

多目标 RMSE 仍有明确差异。官方 FEV 对两个目标误差 1、9 的数组得到 5，内部 pooled RMSE 得到 `sqrt(41)=6.4031242374`。归档核验实际执行这个反例，不把单目标一致扩大为多目标一致。

本次没有调用 FEV 的官方 Task/window materialization，也没有跑官方 GIFT-Eval 数据与完整 scorer。缺失真值、更多目标的 WQL 归一化、更多指标及特殊边界不在此次差分覆盖范围内。

## 6. 证据文件与重放

[证据目录](../evidence/native_chronos2_etth1/) 包含机器摘要、归档 checksum 和完整 `audit_bundle.tar.gz`。归档含 `primary/`、`repeat/` 两次运行，每次包括 audit、真实 backend smoke、benchmark plans/acceptance、执行事件、请求、预测原始产物、评分 target 和 evidence。`file_manifest.json` 对全部 **898 个数据文件**记录 SHA256 和长度；含 manifest 共 899 个文件。

归档核验不做模型推理。它同时检查文件成员和 digest、连续事件流、run/job 完成状态、请求身份、模型/策略身份、原生输入摘要、持久化预测与 audit 的字节一致性、target、完整指标记录、evidence ID、计划分母、探针关系与两次预测一致性。它不只是重新打印 summary。

只安装核心依赖即可重放保存证据：

```bash
python -m pip install -e .
python scripts/verify_chronos2_native_bundle.py \
  evidence/native_chronos2_etth1/audit_bundle.tar.gz --verify-source
```

结果应为两次各 48 个 verified jobs、0 failed jobs、244 个验证的 durable events，以及 48 个逐字节相同的预测。带官方 FEV 对照需要下面的锁定环境，再给核验命令加 `--official-fev`。

重新运行真实 checkpoint：使用此分支源码，创建新 Python 3.12 环境，安装固定依赖并下载固定模型 revision：

```bash
uv venv .venv-native --python 3.12
uv pip install --python .venv-native/bin/python \
  -r constraints/chronos2_native_cpu.txt --index-strategy unsafe-best-match
uv pip install --python .venv-native/bin/python -e .
.venv-native/bin/hf download amazon/chronos-2 \
  --revision 29ec3766d36d6f73f0696f85560a422f50e8498c
```

下载上表中固定 revision 的 [ETTh1.csv](https://raw.githubusercontent.com/zhouhaoyi/ETDataset/1d16c8f4f943005d613b5bc962e9eeb06058cf07/ETT-small/ETTh1.csv)，然后：

```bash
# 以下旧 writer 命令仅适用于本归档记录的历史执行提交。
# 当前版本的新运行使用 tsfm-study，见 research_study_entry.md 的机制探针配置。
HF_HUB_OFFLINE=1 .venv-native/bin/python scripts/run_chronos2_native_study.py \
  --dataset /path/to/ETTh1.csv --output .artifacts/my-native-study \
  --threads 2 --clean-environment \
  --source-commit 742ae176ad6f7a54997ee0aa7b985e300afda075
.venv-native/bin/python scripts/run_chronos2_native_study.py \
  --verify .artifacts/my-native-study/audit.json --official-fev
```

输出目录必须为空，避免覆盖证据。`--clean-environment` 会逐项核对 67 个约束版本和 Python 3.12；其 attest 还依赖操作者确实新建环境，本次实际按上述方式新建并安装。新机器的浮点实现可能产生微小数值差异；本次逐字节重复证据的范围是同一 CPU 主机、同一固定环境中的两个独立进程。

## 7. 尚未关闭的能力与下一步

真实 native manifest 放在 `evidence/candidates/`，供本 PR 审阅；`evidence/accepted/` 的人工接纳边界保持不变。本次不关闭 DE-LU A7，也不声明整个 G4 或全部模型后端通过验收。

尚未验证：静态特征、联合多系列、类别协变量、GPU、其他 checkpoint/包版本、模型训练、学习型基线、正式外部 benchmark 全协议，以及 ETTh1 与 checkpoint 预训练集是否重合。模型卡不能替代具体时间范围的重合审计，故记录为未知。

后续研究优先扩大预先声明的窗口和数据来源，保留同历史的未来信息配对，并按 regime、horizon 和变量质量观察误差；不要先为这八个窗口调参然后重新宣称验证。再加入明确训练截止与预算的 DLinear/PatchTST，并沿用同一合法输入、评分核和失败分母。对外扩展时，逐项接入官方 materialization 与 scorer，把多目标归约差异显式转换或标记，不凭 bridge 接口存在就宣布协议同口径。

## 8. 交付验证

Python 3.12 完整测试 **431 passed**，pinned Ruff 检查通过，新增/修改的 Python 文件格式检查与 `git diff --check` 通过。新增归档回归测试会实际重放保存的真实预测与执行状态，并确认预测摘要篡改、删除案例同时缩减分母、任务定义篡改、指标篡改及执行事件篡改被拒绝。

官方 FEV + 源码 digest + 全文件/事件核验结果保存在 [verification.json](../evidence/native_chronos2_etth1/verification.json)。仅核心依赖的归档重放也独立通过；真实 backend candidate、原有 synthetic reference、DE-LU A5/A6 evidence 的 schema 校验通过。上述是本地验证记录，草稿 PR 的目标是 G4 分支，不把它描述为 main 的 hosted CI 接纳。
