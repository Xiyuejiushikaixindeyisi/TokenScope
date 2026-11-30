# DeepSeek-V4.1-Flash 双 appid 离线探索报告（B=128）

- 生成时间（UTC）：2026-11-23T09:16Z 起，报告完成于 2026-11-23
- 主机：aarc22885；执行用户：zhangxiyue（uid=1015，gid=2006）
- session ID：**未知**（未提供；不使用本机作者ID或 service_instance_id 代替）
- 作业目录 JOB：`/home/aarc/zhangxiyue/TokenScope/artifacts/agent_runs/ds41-explore-20261123T091721Z-164207`
- 解压目录 EXTRACT：`/home/aarc/zhangxiyue/10.20_Trace_extract/DeepSeek-V4.1-Flash-1017-Core-200K-11.23-extracted-20261123T091721Z-164207`
- 本报告唯一回传物。所有脚本、样本索引、编码资产副本、ledger、结果、证据均留在 JOB 现场，不额外回传 zip/json/csv。

> 
> 任务边界：本次为**小样本离线探索 + 参数敏感性检查**。不新增产品页面，不部署新版 TokenScope，不进入现有容器运行分析，不修改任何正式产品文件/镜像/state，不调用推理或业务接口，无 Git 提交。只有该 CSV 无法验证真实 NPU/vLLM-Ascend 状态恢复、真实 KV 命中或端到端性能。

---

## 0. 结论表（先给结论）

| 项目 | com.huawei.gtsdata.datalinkpro | com.huawei.procurement.ioc.pur_pias |
| --- | --- | --- |
| 全量逻辑记录 | 2,872 | 7,411 |
| 实际样本数 N（进入回放） | 81 | 98 |
| 编码证据等级 | `official_assets_conditional`（见 §3，含 1 个披露的伪造控制 token） | 同左 |
| 主口径 mtp=True ΣP / ΣH / ΣC | 3,993,594 / 3,702,912 / 290,682 | 3,992,294 / 3,673,216 / 319,078 |
| 主口径理想命中率 ΣH/ΣP | **92.72%** | **92.01%** |
| 无 MTP 对照 ΣH / ΣC / 命中率 | 3,712,512 / 281,082 / **92.96%** | 3,685,632 / 306,662 / **92.32%** |
| 主要问题 | ①全量源 JSON 非法（`temperature: .1`）②system 中"作战地图"身份串漂移 ③system 中时间戳漂移 ④tools 集合随会话变化 | ①system 会话时钟 `现在是 YYYY-MM-DD HH:MM` 漂移 ②少量请求模板体长度突变 |
| 最有价值已实算单项 | `P1_identity_norm`：Δ命中率 **+0.068pp**，ΔC **−2,734**（mtp=True） | `P1_clock_norm`：Δ命中率 **+0.612pp**，ΔC **−24,406**（mtp=True） |
| 可信量化 | 有（基于披露的近似编码） | 有（同上） |

**一句话**：两用户样本内理想命中率都很高（~92%）。datalinkpro 的最大问题不是命中率而是**源数据 JSON 非法**（现有 TokenScope 提取器会直接拒绝）；命中率层面的可治理项主要是 system 中身份/时间漂移，收益有限（<1%）。pur_pias 的会话时钟漂移是**真实且可被现有 L1 探测器部分命中**的低复用来源，规范化可降低计算 Token 约 7.6%。两者均**未**达到"长尾显著、值得大改"的程度；真实收益需业务确认语义后方可主张。

---

## 1. 身份与范围

### 1.1 输入压缩包

| 字段 | 值 |
| --- | --- |
| 绝对路径 | `/home/aarc/zhangxiyue/10.20_Trace_extract/DeepSeek-V4.1-Flash-1017-Core-200K-11.23.rar` |
| 字节数 | 38,588,342 |
| 完整 SHA256 | `d0cbe6aaee8057a1325d8f44f9f501fb5b9f182bf045614251e34ac66d907a57` |
| 类型 | RAR5（`Rar!\x1a\x07\x01\x00`，锁定位，Unix） |

解压工具：宿主 `unar`/`lsar`（p7zip 16.02 与 7z 无法打开该 RAR5；宿主无网络，无法 pip 安装 rarfile）。成员清单确认**仅一份普通 CSV**，无链接、无绝对路径、无 `..` 越界、无加密成员。

| 解压结果 | 值 |
| --- | --- |
| 包内原名 | `DeepSeek-V4.1-Flash-1017-Core-200K-11.23.csv` |
| 落盘名 | `EXTRACT/input.csv`（先写 `input.csv.partial`，校验字节数一致后改名） |
| 字节数 | 1,905,888,422 |
| 完整 SHA256 | `4f4c529d60541a4e3e0cf826c66c252a99a5deb6ca7cbeb3fc4657020b7aa1ad` |

### 1.2 CSV 结构

- 表头：`hash_id,appid,model_handle_start_time,completion_tokens,request_input`（必需列齐全，无重名，无额外列）。
- 流式读取：Python 标准库 `csv`，`encoding='utf-8-sig'`、`newline=''`、`field_size_limit(2^31-1)`。未使用 `split(',')`/`wc -l`/物理行号当请求数。
- 时间列格式：`DD/MM/YYYY HH:MM:SS.ffffff`，按既有 UTC 假设解析（无时区后缀，未加减 8 小时）；保留到纳秒。
- 逻辑记录总数：**10,283**；仅 2 个 appid，无第三 appid：

| appid | 逻辑记录 | 结构有效 | 拒绝 | 重复 hash_id | request_input 字节 min/max | 时间范围（UTC） |
| --- | --- | --- | --- | --- | --- | --- |
| com.huawei.gtsdata.datalinkpro | 2,872 | 2,872* | 0* | 0 | 1,594 / 318,223 | 2026-11-22T15:13:57.577Z → 2026-11-23T01:03:49.942Z（**全量**） |
| com.huawei.procurement.ioc.pur_pias | 7,411 | 7,411* | 0* | 0 | 715 / 603,296 | 2026-11-22T02:04:53.469Z → 2026-11-23T02:11:28.653Z（**全量**） |

* "结构有效"是**应用 `: .digit → : 0.digit` 修复后**的 JSON 可解析计数（详见 §1.3）。`request_input.model` 全部为 `DeepSeek-V4.1-Flash-1017-Core-200K`，无跨模型行需隔离。

> 
> 注：上表时间范围为**全量记录**范围；本报告实际深度分析的样本时间窗更窄，见 §1.4。

### 1.3 关键数据质量缺陷（必须先说明）

全量 10,283 条中 **2,883 条** `request_input` 含非标准 JSON 片段 `"temperature": .1`（缺前导 0），其中：

- **datalinkpro：2,872 / 2,872（100%）全部含此缺陷**；
- pur_pias：11 / 7,411 含此缺陷。

该缺陷使 Python `json.loads` 及 TokenScope 现有 `token_content` 提取器（`extraction.loads`）判定为 `INVALID_JSON` 并拒绝。本报告在**只读不改原CSV**的前提下，对所有分析在内存中做 `: .digit → : 0.digit` 的单点修复（正则 `: \.(\d)`），并在 §7 记录该修复使现有探测器从"无法检查"变为"可检查"。**这是数据源侧缺陷，不是模型/产品问题。**

### 1.4 采样规则与完整源键清单

- 每个 appid 独立：结构有效请求按 `(time_ns, source_record_index)` 升序，从最早记录起取**连续前段**；上限 `N≤128`、`原始request_input累计≤32 MiB`、`prompt Tokens累计≤4,000,000`；单条原文 >8 MiB 视为资源边界停止点（不截断）。
- 通过第一遍元数据索引定位候选，第二遍只取候选完整原文编码；加入下一条会超预算即停止该用户选取（**不跳过短请求向后补齐**）。
- 实际结果（两用户均因 **4M token 预算**停止，非按收益挑选）：

| appid | 可用 | 选中候选 | 实际编码成功 | 累计原始字节 | 累计 prompt Tokens | 停止原因 | 编码失败 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| datalinkpro | 2,872 | 128 | **81** | 22,744,665 | 3,993,594 | would_exceed_4M_tokens | 0 |
| pur_pias | 7,411 | 128 | **98** | 21,579,747 | 3,992,294 | would_exceed_4M_tokens | 0 |

- 样本时间窗（实际编码子集，UTC）：
  - datalinkpro：2026-11-22T01:00:01.527Z → 2026-11-22T03:14:52.446Z，sri 19…99
  - pur_pias：2026-11-22T01:15:01.773Z → 2026-11-22T02:24:02.048Z，sri 376…3112
- 发现段/后段分界（前 75% 为发现段，余为后段检查）：
  - datalinkpro N=81：发现段 60，后段 21
  - pur_pias N=98：发现段 73，后段 25
- 样本清单完整 SHA（按顺序：appid/sri/hash_id/time_ns/raw_sha256/P）：`654dd76b33d73bdef51acc034519301654564d3e178eeefab0bb483c6deadd60`
- 排除/失败/预算计数：编码失败 0；因 token 预算截断：datalinkpro 少编码 47 条、pur_pias 少编码 30 条（未无限向后补齐）。

**完整源键清单（sri 序列，≤256 条，直接嵌入）**

- datalinkpro（81）：`19,27,387,119,120,396,1132,128,1,4,129,141,2,148,6,7,1681,3,5,8,1727,3099,9,151,11,383,10,14,3231,13,3953,16,12,4402,15,17,443,23,4607,5832,149,20,18,21,842,150,301,364,22,24,30,25,380,1155,408,26,33,36,1220,5908,5918,28,419,44,35,6082,431,714,7310,37,715,7834,2664,125,98,8457,8499,94,3569,95,99`
- pur_pias（98）：`376,862,29,384,5922,31,5925,5992,34,40,6181,32,6209,42,45,38,39,1227,1228,1645,43,46,41,50,47,719,732,818,54,7366,48,1734,873,7433,51,52,55,2196,7437,7476,918,49,7532,1467,56,58,53,7567,57,2265,7578,59,60,65,70,2923,67,71,1500,68,61,7841,72,69,74,73,1518,1544,7874,1609,76,1631,77,78,1653,7884,62,63,2933,80,2935,2939,3100,64,7885,1659,1667,7891,75,3101,66,79,1826,81,8000,3111,85,3112`

---

## 2. 保护边界与基线（详见 §9）

- 现有服务 `tokenscope-v3-c04-acceptance-monitoring-1`：容器 ID `dac525dc6093…a038e5`，镜像 `tokenscope/full-service:tokenscope-v3-c04-20261112`（镜像 ID `sha256:f2162dfc…f1e8b466`），StartedAt `2026-11-12T12:49:58.512Z`，RestartCount **0**，healthy，端口 `127.0.0.1:18002`。
- 交付源码 commit：`57fe9f64d78f6363ee18a12ff97693e00ae1fe3d`；`algorithm_version=full-block-mtp-v1`，`code_version=0.1.0.dev6`。
- **全程未进入运行中的服务容器做分析**。所有编码/回放/探测器调用都在**新的一次性离线容器**（`--network=none --read-only --user 1015:2006 --cap-drop=ALL --memory=6g`，只挂载只读 `EXTRACT` 与可写 `JOB`）内完成；旧 state `/mnt/sde/.../tokenscope-v3-c04-state-20261112T123613` **从未挂载**进离线作业。

---

## 3. 编码身份（先解决，再计算）

### 3.1 身份结论

- **模型架构固定为 `DeepSeek-V4.1-Flash`**；CSV 内 `model` 字段为部署名 `DeepSeek-V4.1-Flash-1017-Core-200K`（仅作原始部署名保留，未据此推导 tokenizer revision / thinking / 截断 / TP / MTP）。
- 交付镜像内 `deepseek_recipe==0.2.0` 提供 **`DeepseekV41Encoding`** 与 **`ModelVersion.DeepseekV41Flash`**（V4.1 渲染路径）。参考 revision 见产品 asset lock：`935817c66f5d6e64838f419692545f06787e485f`。
- **现场唯一可用 tokenizer 是官方 `DeepSeek-V4-Flash-0731`**（revision `7872f01b1d1fe23eabc4c98b48bffcef5a386062`，tokenizer.json SHA `8f9f37ca…c8633cf`，tokenizer_config SHA `6ac8c8dc…0d8547`）。**无 V4.1 tokenizer**，宿主与容器均无网络，无法获取官方 V4.1 编码文件。
- V4.1 渲染会输出控制 token **`<｜System｜>`**，该 token **不在** V4-Flash-0731 词表中（实测被切成 5 个普通 token）。因此直接用 V4 tokenizer **无法编码** V4.1 thinking/非thinking 渲染（100% 真实请求编码失败，见 §3.3）。

### 3.2 采用的近似方案（披露式，exploration_only）

为使编码可行，在**未改动官方 base BPE vocab/merges** 的前提下，仅在 `added_tokens` 追加**一个**控制 token `<｜System｜>`（id=129280，`tokenizers.Tokenizer.add_special_tokens(AddedToken(special=True, normalized=False))`）。生成物 `assets/approx-v41.tokenizer.json`，SHA `2a761c33dde6ec0339e29567305883404a84dc78e16c83e19c2306dcbc028d6c`。

- **分类：`official_assets_conditional`**。这是"官方渲染路径 + 官方 base 词表 + 1 个披露伪造控制 token"的条件近似，**不是**已验证 V4.1 tokenizer，离线缓存结果仍为近似。
- 特殊 token 核查（base 词表）：`<｜begin▁of▁sentence｜>`(0)、`<｜end▁of▁sentence｜>`(1)、`<｜User｜>`(128803)、`<｜Assistant｜>`(128804)、`<think>`(128821)、`</think>`(128822)、`｜DSML｜`(128825) **均在**；**仅 `<｜System｜>` 缺失**（已补，id 未经验证，可能撞真实 V4.1 id）。
- 有效模式：CSV **无顶层 `thinking` 字段**，thinking 由 `chat_template_kwargs` 解析（镜像产品 `ModelEncoder.options()` + `render_deepseek` 语义）：
  - datalinkpro：`{thinking:true, enable_thinking:true}` 2,801；无 kwargs（默认）55；`{thinking:false, enable_thinking:false}` 16。
  - pur_pias：`{reasoning_effort:high, thinking:true}` 7,410；`{enable_thinking:false}` 1。
  - 采用 `ConversionOptions(default_thinking_mode=False)` 后按请求显式 `thinking:{enabled|disabled}`，`reasoning_effort` 透传；**未默设 thinking=false 后忽略数据**，而是按真实 kwargs 值编码。

### 3.3 编码校验

| 校验 | 结果 |
| --- | --- |
| 小样本前 3 条 + 首条含 tools + 首条含工具返回 | 两次编码 IDs 完全一致（确定性） |
| 独立官方 reference 比对 | **不可用**（无官方 V4.1 tokenizer，无网络）——不声称已验证与现场等价 |
| 真实请求编码（前 20/用户，用原 V4 tokenizer） | **0% 成功**，全部 `special token "<｜System｜>" is not in the added vocabulary` |
| 真实请求编码（用近似 tokenizer） | **100% 成功**（datalinkpro 20/20、pur_pias 20/20） |
| 近似 vs V4 token 数差 | datalinkpro 均值 −96、pur_pias 均值 −108（源于 V4.1 更短的 thinking 前缀，非缺失内容） |

**最小补件要求（未来）**：官方 `DeepSeek-V4.1-Flash` 的 `tokenizer.json`（或至少其 `added_tokens`/special-token 表含 `<｜System｜>` 的真实 id），固定 revision + sha256；以及该 appid 的有效 thinking 默认与 `reasoning_effort` 映射的部署确认。

---

## 4. 仿真器与 B=128

- 直接复用镜像内 `tokenscope.monitoring.simulation.FullBlockStrategy` + `PrefixLedger`（源文件 `simulation.py` SHA `10e6d20e…50a0be17`；`domain.py` SHA `b235a9f5…f4655a4`；`shards.py` SHA `1ea61456…071e76e4`）。**未重写匹配算法**，未调用会校验正式 ModelId 注册或初始化产品 state 的服务管线。
- 参数：`block_size=128`，`cp_world_size=1`，有效 B=128，prefix caching 启用，无容量限制，先查后发布，沿用原末尾限制（`limit=max(len-1,0)//B`）。
- **主口径 mtp=True**（额外退一块，沿用现有默认规则，属旧策略假设，非 V4.1 部署 MTP 已确认）；另报 **mtp=False** 敏感性值。
- 每个（用户/编码模式/方案/MTP）使用**独立新的 ledger 文件**；空缓存起步，不跨 appid、不跨编码 namespace 共享。
- `OfflineSettings` 仅提供原策略所需只读参数对象，**未修改**产品 `ModelSettings`、注册表或模拟器。

### 4.1 合成校验（与真实结果分表，不混入业务统计）

| 用例 | 期望 | 实测 |
| --- | --- | --- |
| 两次完全相同 257 Tokens，第 2 次 mtp=True | H=0 / 128 | H=0 / **128** ✔ |
| 两次完全相同 257 Tokens，第 2 次 mtp=False | H=0 / 256 | H=0 / **256** ✔ |
| 两次完全相同 256 Tokens，第 2 次 mtp=True | H=0 / 0 | H=0 / **0** ✔ |
| 两次完全相同 256 Tokens，第 2 次 mtp=False | H=0 / 128 | H=0 / **128** ✔ |
| 同 IDs 不同 appid | B 不命中 A | H=0 ✔ |
| 同 IDs 不同 encoding namespace | 不跨命名空间命中 | H=0 ✔ |

`assertion_result = ALL_SYNTHETIC_ASSERTIONS_PASS`；逐请求断言 `P==H+C`、`0≤H≤P`、`H%128==0` 全部通过。

---

## 5. 主结果（B=128，空缓存冷启动）

指标口径：整数汇总 `ΣH/ΣP`（不平均逐请求百分比），`C=P−H`。C **不是**含逐层 replay/draft/state 重建的真实引擎执行量；本 CSV 无实际 cached_tokens/部署恢复 trace，**不能**宣称真实命中校准、真实 KV 节省、时延/吞吐提升。

### 5.1 datalinkpro（N=81）

| 口径 | ΣP | ΣH | ΣC | 理想命中率 |
| --- | --- | --- | --- | --- |
| 全样本 mtp=True（主） | 3,993,594 | 3,702,912 | 290,682 | **92.72%** |
| 全样本 mtp=False | 3,993,594 | 3,712,512 | 281,082 | **92.96%** |
| 发现段(60) mtp=True | — | 2,844,928 | — | 93.64% |
| 后段(21,承接前段缓存) mtp=True | — | 857,984 | — | 89.79% |

### 5.2 pur_pias（N=98）

| 口径 | ΣP | ΣH | ΣC | 理想命中率 |
| --- | --- | --- | --- | --- |
| 全样本 mtp=True（主） | 3,992,294 | 3,673,216 | 319,078 | **92.01%** |
| 全样本 mtp=False | 3,992,294 | 3,685,632 | 306,662 | **92.32%** |
| 发现段(73) mtp=True | — | 1,989,760 | — | 88.54% |
| 后段(25,承接前段缓存) mtp=True | — | 1,683,456 | — | 96.47% |

> 
> 后段指标为"同一样本后段检查"（承接前段回放形成的缓存），**不**声称独立现场验证。datalinkpro 后段命中率低于前段，因后段含多条模板/工具集突变的低复用请求。

### 5.3 逐请求复用分布（说明"低复用"位置）

- datalinkpro：逐请求 H/P 中位 98.2%，均值 86.6%；最低复用（排除首条冷启动）sri=27/1132/7834/125 均 0%（这些请求 system 身份/模板与既有前缀在很靠前处即分叉）。
- pur_pias：中位 95.7%，均值 87.2%；最低复用 sri=1631（1.9%）、39/3112/873（~12%）。

---

## 6. 问题与探测器矩阵（实际调用，非只读源码）

探测器在离线容器内以**真实 `RequestView`/`RequestComparison`** 构造后调用；未手搓 finding。函数与源文件 SHA：

- `prefix_findings_v3.pair_prefix`：`6700ea36…d3e2fcd6`
- `session_clock_v3.clock_fields`：`b45659aa…b6d3904`
- `clock_discovery_v3.pair_clock`：`13b0d837…6c245e`
- `structure.common_prefix`：`2380f61a…4338f6`
- `token_content.current_plugin.CurrentTokenContentPlugin`：`16def72a…07db1d`
- `analysis_common.plugins`：`87d580f1…3ba0c8d`

| # | 问题线索 | 现象（实测） | 映射规则/入口 | 实际调用结果 | 触发/未触发原因 | 产品接入 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | pur_pias system 会话时钟漂移 | [376,39]/[39,873]：system 等长 10487，仅第 3 个 timestamp 槽 `09:15→09:24→09:30`，tools 完全一致 | L1 `pair_prefix`；`dynamic.slots_in_text`+`valid_timestamps` | **触发 L1**，`recipe.kind=dynamic_remove, pattern=timestamp, slot_index=3`，pointer `/messages/0/content` | 两请求同模板同长度、仅时间槽变→动态槽可定位 | 需产品接入（V4.1 未注册；当前候选调度未注册） |
| 2 | pur_pias 时钟（显式标签） | 同一批数据**无** `<session_clock>...</session_clock>` 标签 | `pair_clock`（要求 `locate_clock_blocks` 找到成对标签） | **未触发**（`CLOCK_NOT_PRESENT`，`pair_clock` 返回 None） | 现网时钟探测器要求显式标签语法；本数据为自然语言"现在是…"，不在其语法内 | 属覆盖缺口：L1 动态槽能命中，专用 clock 归一化不能 |
| 3 | pur_pias 模板体突变 | [2923,3112]：system 长度 4443 vs 10487（不同模板体），tools 相同 | L1 `pair_prefix` | **未触发**（0 recipes） | 长度/形状不同，非纯动态槽；是"整段模板差异"，不属 L1 安全槽 | 不适用；不应被当作可安全删除的重复 |
| 4 | datalinkpro 身份串漂移 | [19,27]/[19,1132]/[26,7834]：system 在 char 18–26 分叉，`作战地图821版本-004`↔`-003`↔`作战地图Agent`↔`作战地图草稿态汇总`，3/5 对 tools 一致 | L1 `pair_prefix`（依赖 timestamp/path 槽） | **未触发**（0 recipes） | 身份串不是 timestamp/path，`slots_in_text` 不识别；**现有 L1 规则未覆盖** | **真实覆盖缺口**。本轮以 `exploration_only` 启发式探针处理（见 §8），不冒充已有探测器 |
| 5 | datalinkpro 时间戳漂移 | system 内 `2026-11-22 08:57/09:00/09:42/11:13` 多值 | L1 `pair_prefix` timestamp 槽 | 部分对**未触发**（因身份串更靠前先分叉，L1 要求整段同形） | 身份串分叉使 `dynamic_recipes` 形状不等→不生成 timestamp 配方 | 需先解决 #4 才能让 #5 在同段生效 |
| 6 | datalinkpro 源 JSON 非法 | 2,872/2,872 含 `temperature: .1` | `token_content.extraction.loads` | **原始被拒 `INVALID_JSON`**；内存修复后 T3 可运行（见下） | 数据源序列化缺陷 | 需数据源修复；产品侧可作为"拒收原因"上报 |
| 7 | 单请求内重复载荷（T3） | datalinkpro sri=1132：1115 units，59 个 tool_result 可比较 | `duplicates.run_duplicates`（T3） | **`status=completed, condition=not_met`，0 重复**（修复 JSON 后） | 无父子重复/结构重复；跨请求共同历史不计入单请求冗余 | 不构成可删除项 |
| 8 | 大工具返回/字段负担（T2/T4） | sri=1132：T2 出 9 个 `optimization_opportunity`（"内容修改待业务确认"） | `rules.run_inventory_rule`（T2/T4） | T2 **completed** 出 9 条**非结论性**候选；T4 `NO_APPLICABLE_POLICY` | 无业务阈值/白名单，只能给体量线索，不伪造超限策略 | 不构成"过度保留"结论 |
| 9 | pur_pias 工具结果内嵌 JSON | sri=1631 等：`/messages/{7,8,9,10,22,30,32,34}/content` `INVALID_EMBEDDED_JSON` | `extraction.embedded_json` | T2/T3/T4 **partial**（`LOCAL_EXTRACTION_INCOMPLETE`） | 工具返回内含非 JSON 文本被当 JSON 尝试解析失败（局部提取限制） | 提取器局限，非模型问题；需更宽松的 embedded 判定 |

**结论边界**：直接函数调用命中只能证明"本次证据能触发函数"，**不**证明现有产品候选调度/自动流程一定能找到它；产品本身仍未注册 V4.1。

---

## 7. 代表证据卡（脱敏，结构保留；原始 SHA 在脱敏前计算）

> 
> 脱敏说明：下文 system 片段仅保留结构差异所需的少量上下文，业务细节以 `…` 略去；原始整条 prompt 不嵌入。原始 `raw_sha256` 见 §1.4 清单与 `results/samples.json`。

### 卡 1 — pur_pias 会话时钟漂移（L1 已触发）

- 源键：`com.huawei.procurement.ioc.pur_pias` sri=376 ↔ sri=39
- system 字符 LCP=2461，两段等长 10487，tools **字节完全一致**
- JSON Pointer：`/messages/0/content`
- 前后片段（脱敏）：
  - 376：`## 当前时间  现在是 2026-11-22 09:15（周日）。回答日期、时间相关问题时…`
  - 39 ：`## 当前时间  现在是 2026-11-22 09:24（周日）。回答日期、时间相关问题时…`
- 探测器：`pair_prefix` → **L1 / dynamic_remove / pattern=timestamp / slot_index=3**；`pair_clock` → 未触发（无 `<session_clock>` 标签）

### 卡 2 — pur_pias 模板体突变（不可当纯动态槽）

- 源键：sri=2923 ↔ sri=3112；system 长度 **4443 vs 10487**，tools 相同
- 探测：`pair_prefix` 0 recipes。属整段模板差异，**不**应作为安全删除项。

### 卡 3 — datalinkpro 身份串漂移（现有 L1 未覆盖）

- 源键：sri=19 ↔ sri=27（另 19↔1132、26↔7834）
- system 字符 LCP=26；tools 3/5 对一致
- 片段（脱敏）：
  - 19 ：`# 高级自进化智能体 我是 作战地图821版本-004。\`作战地图821版本-004` 是我的唯一身份…`   - 27 ：`# 高级自进化智能体 我是 作战地图821版本-002。`作战地图821版本-002` 是我的唯一身份…`   - 7834：`…我是 作战地图Agent。…`（tools 集合亦变化，31→44）
- 探测：`pair_prefix` 0 recipes（身份串非 timestamp/path）。→ 本轮启发式探针（§8 `P1_identity_norm`），标 `exploration_only`。

### 卡 4 — datalinkpro 时间戳多值

- system 内 distinct：`2026-11-22 08:57 / 09:00 / 09:42 / 11:13`
- 因身份串更靠前分叉，L1 对同段 timestamp 未能单独命中（见卡 3）。

### 卡 5 — 单请求重复（T3 反例：看起来重复但不可判为冗余）

- 源键：datalinkpro sri=1132；1115 units，59 个 tool_result 可比较
- `run_duplicates` → `completed / not_met / 0` 重复。**保留为"不能判异常"的正常反例。**

---

## 8. 修改方案与实算收益

方案**仅依据发现段证据**选择，未按后段收益挑选；每个方案独立从原样本出发、独立空 ledger、完整回放全部请求（含未修改请求）；before/after 同样本/顺序/模型/编码/B/CP/MTP/末尾策略；同时给 mtp=True（主）与 mtp=False。每用户≤4 方案，实际各用 1 个低命中/内容方案（无第二类合格候选，不凑数）；无可合理组合的联合方案（各用户仅 1 项），故未评估联合。

### 方案 A（pur_pias）`P1_clock_norm` — L1 会话时钟规范化

- 作用域：`messages[*]`（role∈system/developer）字符串 content
- 匹配/转换：正则 `(现在是\s*)\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}` → `\1<session_clock>NORMALIZED</session_clock>`
- 前置校验：仅当 content 命中该模式才改；未命中不动。协议校验（tool_call_id 配对）0 破坏。
- 语义影响：**业务语义未验证的反事实**（改变时间感知）。

| 指标 | mtp=True | mtp=False |
| --- | --- | --- |
| N / 命中修改请求数 | 98 / 85 | 98 / 85 |
| P_before → P_after | 3,992,294 → 3,992,464 | 同左 |
| H_before → H_after | 3,673,216 → 3,697,792 | 3,685,632 → 3,710,208 |
| C_before → C_after | 319,078 → 294,672 | 306,662 → 282,256 |
| Δ命中率 | **+0.6116pp**（92.0077%→92.6193%） | +0.6116pp |
| 减少计算 Token ΔC | **24,406** | 24,406 |
| 计算 Token 降低比例 | 7.649% | 7.959% |
| 输入 Token 变化 ΔP | +170 | +170 |
| 发现段命中率 | 88.54%→89.25% | — |
| 后段命中率 | 96.47%→96.95% | — |

逐请求：仅 5 条 dH≠0，其中 3 条低复用请求显著回升：sri=39 H 1152→8704(+7552)、sri=873 1152→8704(+7552)、sri=3112 1152→9600(+8448)。**注意 ΔP 为正（+170）而 ΔC 为负**：因规范化为 `<session_clock>NORMALIZED</session_clock>` 略增字符，但换来大段前缀复用，命中率与 C 同向改善。

### 方案 B（datalinkpro）`P1_identity_norm` — L1 身份串规范化（exploration_only 启发式）

- 作用域：`messages[*]`（system/developer）content
- 匹配/转换：`(我是\s*)([^\s。\`]{1,40})(。?)`→`\1<agent_identity>\3`；再 \`\` (`)(作战地图[^`]{0,30})(`) `→` \1<agent_identity>\3 ``
- 前置校验：仅命中才改；协议校验 0 破坏；JSON 仍合法。
- 语义影响：**业务语义未验证的反事实**（改变自我身份描述）。

| 指标 | mtp=True | mtp=False |
| --- | --- | --- |
| N / 命中修改请求数 | 81 / 77 | 81 / 77 |
| P_before → P_after | 3,993,594 → 3,993,292 | 同左 |
| H_before → H_after | 3,702,912 → 3,705,344 | 3,712,512 → 3,715,456 |
| C_before → C_after | 290,682 → 287,948 | 281,082 → 277,836 |
| Δ命中率 | **+0.0679pp**（92.7213%→92.7892%） | +0.0808pp |
| 减少计算 Token ΔC | **2,734** | 3,246 |
| 计算 Token 降低比例 | 0.941% | 1.155% |
| 输入 Token 变化 ΔP | −302 | −302 |
| 发现段命中率 | 93.64%→93.70% | — |
| 后段命中率 | 89.79%→89.90% | — |

逐请求：5 条 dH≠0，主要 4 条低复用请求回升：sri=27 H 0→768、sri=1132 0→768、sri=7834 0→512、sri=125 0→512；1 条轻微负收益 sri=4402 70784→70656(−128)（规范化后该处与前缀分叉点变化，已如实保留，未隐藏）。

### 方案 C（datalinkpro）`P2_timestamp_norm` — L1 时间戳规范化（补充项，0 风险方向）

- 作用域：system/developer content；`\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}` → `<timestamp>`
- 语义影响：业务语义未验证的反事实。

| 指标 | mtp=True | mtp=False |
| --- | --- | --- |
| N / 修改请求数 | 81 / 77 | 81 / 77 |
| Δ命中率 | +0.0047pp | +0.0047pp |
| ΔC | 232 | 232 |
| 计算 Token 降低比例 | 0.080% | 0.083% |
| ΔP | −616 | −616 |

> 
> 说明：因身份串更靠前先分叉（卡 3/4），单做时间戳规范化收益极小；**必须先解 #4 身份串** 才能让时间戳在同段生效。方案 B 与 C 字段不冲突，但同属 system 首段且 C 收益被 B 覆盖大半，联合评估意义有限，未强行合并。

### 收益表汇总（全样本整数；发现段/后段见各方案表）

| 用户 | 方案 | 修改数 | Δ命中率(mtp T) | ΔC(mtp T) | C降比 | ΔP | 语义 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| pur_pias | P1_clock_norm | 85/98 | +0.6116pp | −24,406 | 7.649% | +170 | 未验证反事实 |
| datalinkpro | P1_identity_norm | 77/81 | +0.0679pp | −2,734 | 0.941% | −302 | 未验证反事实 |
| datalinkpro | P2_timestamp_norm | 77/81 | +0.0047pp | −232 | 0.080% | −616 | 未验证反事实 |

> 
> 编码工作量：基线+各方案各自仅编码一次（两 MTP 口径复用同一 IDs），两用户合计编码输入 Tokens ≈ 4M×（1 基线 + 2 方案 ≈ 3 遍）≈ 12M < 32,000,000 上限；样本本身 ≤4,000,000。

---

## 9. 关键代码与原始输出

### 9.1 新增脚本完整 SHA（全部位于 JOB/scripts）

| 脚本 | SHA256 | 作用 |
| --- | --- | --- |
| index_csv.py | `bb9c7e11023ea186771cc292ad20be21517f62a938dc05edd6a2454de85ff1b7` | CSV 轻量元数据索引 |
| replay_adapter.py | `1fefd1c333a8ad2cd048367e7872ce623d863fcfac1477aed47a62875c3097c6` | 原仿真器只读适配（OfflineSettings + replay_one_scope） |
| synthetic_check.py | `363c44805c5f7f797a8929551ceb52371484f4c7b6269196612e779b97cf8112` | 合成 IDs 校验 |
| probe_encoding.py | `76a17e798c87f69aba64efd9965a3563b963be4cbbbb975f252f083238c1e5c4` | 编码可行性探测 |
| probe_real.py | `1db62c497490eeef7167ec6cb5f3bf52e6783b225cb6c97a46a6526d87ce13ad` | 真实请求编码探测 + special 枚举 |
| build_approx_tokenizer.py | `563c52a33b4d006cd7bbc0ecf88d1d5c7edff426eb5aaaaea27854fbfb365531` | 生成披露式近似 tokenizer |
| probe_approx.py | `753801d51b47e6e18a6410034578a04a1a7a3f430e5f692c315c9ca8d3f04612` | 近似 vs V4 编码对比 |
| run_exploration.py | `c72378f17dc18d1b8ccedcf6eeb8a6eaa17866385bf729e9105cc25c6151b99d` | 采样+编码主流程 |
| run_replay.py | `6e64eccbd0505caf4c3cf64865db41dfff0d3b8b2012cc497435b151b3c04b80` | B=128 回放（mtp T/F） |
| structural_probe.py | `5b237bcf894f286074cf6ffefd027af052585411c086ced9b19a5d912beded2f` | 低复用结构探索 |
| diff_probe.py | `bc2bb9bbb69e6bbe52987e779fd4dc124e6b4ba41a762250cf706de323aca891` | system/tools 前缀差异 |
| debug_detectors.py | `63c0ff20b13c82cdbfd1f49d2f65c62c024120aee1a4d8b9682321b4017f9e98` | 探测器内部槽调试 |
| detector_harness.py | `a803a67f8d6f95aa37f3837100dcbc730e4277cd5f9eb0afaed899ba8aad02fd` | 真实调用 pair_prefix/pair_clock/plugin |
| token_content_repaired.py | `d712a49c0e26f3025f91bc5ff51daaba702a8cdc2d0401cccc71d7cfe86c5efa` | 修复 JSON 后跑 T2/T3/T4 |
| inspect_findings.py | `05a55cceebb42816d755a3e2469129ea6ad0ce1af2405cba38e01c81b45673d8` | 检查 T3 findings / local_errors |
| inspect_t3.py | `c08d7fd5af7ba23f45aa305c3c178de20fdad02ddb734a9f9ae81f7e8a458bd9` | T3 去重明细 |
| inspect_9findings.py | `450fa82e329686edf881b9d8669cec1b345e3b8ca9a349f2991746083002babb` | 检查 9 个 T2 候选 |
| probe_patterns.py | `5e53b743a047af10e5e9521b51a2e9cc6dc0fbc6a80cd896804909f69a16da21` | 各 appid 动态模式枚举 |
| run_plans.py | `f92de8905f2d22ceddc2ece54f7565d33d9fc939d7f52917bc2d68efb1594d01` | 方案应用 + before/after 回放 |
| plan_detail.py | `64c7144f1f1bcece7d1be2ab5220f9835a340b3fcf2a0a07cf898c8fa789e2f0` | 逐请求 dH + 协议校验 |
| evidence_cards.py | `a61625c024824d31e30eaa79b67fb7acea6a72d3474eb907dfd374d275b7df19` | 脱敏证据卡抽取 |

编码资产 SHA：`approx-v41.tokenizer.json`=`2a761c33dde6ec0339e29567305883404a84dc78e16c83e19c2306dcbc028d6c`；base `deepseek-v4-flash-0731.tokenizer.json`=`8f9f37ca37fdc4f5fd36d5cf4d3b0e8392edb4e894fd10cc0d70b4957c8633cf`；`tokenizer_config.json`=`6ac8c8dc065ed118161d02dd532749ae3f52c243deac27872134fae2f50d8547`。

### 9.2 采样选择代码（run_exploration.py 核心片段）

```
for r in rows:
    if len(chosen) >= MAX_N: stop_reason="reached_MAX_N_128"; break
    if r["raw_bytes"] > SINGLE_RAW_LIMIT: stop_reason=f"single_request_over_8MiB(...)"; break
    if cum_bytes + r["raw_bytes"] > MAX_RAW_BYTES:
        stop_reason=f"would_exceed_32MiB_cumulative(...)"; break
    chosen.append(r); cum_bytes += r["raw_bytes"]
# 第二遍编码时：
if cum_tokens + len(ids) > MAX_PROMPT_TOKENS:
    final_stop = f"would_exceed_4M_tokens(next={len(ids)},cum={cum_tokens})"; break
```

### 9.3 编码适配（resolve_options/build_body 核心，镜像产品 options()+render_deepseek 语义）

```
def resolve_options(req):
    kw = req.get("chat_template_kwargs", {}); kw = kw if isinstance(kw, dict) else {}
    o = {}
    for n in ("enable_thinking","thinking","reasoning_effort","clear_thinking","drop_thinking"):
        if n in req: o[n] = req[n]
    o.update(kw); return o
def build_body(req, opts):
    b = json.loads(json.dumps(req)); b.setdefault("model", MODEL_NAME)
    th = opts.get("thinking", opts.get("enable_thinking", None))
    if isinstance(th, bool): b["thinking"] = {"type": "enabled" if th else "disabled"}
    if "reasoning_effort" in opts: b["reasoning_effort"] = opts["reasoning_effort"]
    for k in ("chat_template_kwargs","enable_thinking","clear_thinking","drop_thinking"): b.pop(k, None)
    return b
# 编码：
conv = recipe.ChatCompletionRequest(body).convert(conv_opts).conversation
ids  = enc.encode(conv)   # enc = DeepseekV41Encoding().with_tokenizer(approx_tok).with_special_tokens(SpecialTokens())
```

### 9.4 直接调用原仿真器（replay_adapter.py）

```
@dataclass(frozen=True)
class OfflineSettings:
    model_id: str = "DeepSeek-V4.1-Flash"
    block_size: int = 128
    cp_world_size: int = 1
    mtp: bool = True
    @property
    def effective_block_size(self): return self.block_size * self.cp_world_size

def replay_one_scope(rows, *, appid, encoding_identity, ledger_path, mtp):
    path = Path(ledger_path)
    if path.exists(): raise FileExistsError(path)
    if not encoding_identity or type(mtp) is not bool: raise ValueError(...)
    ledger = PrefixLedger(path)
    strategy = FullBlockStrategy(OfflineSettings(mtp=mtp), encoding_identity, ledger)
    for source_index, ids in rows:
        result = strategy.process(appid, ids)
        p, h, c = len(ids), result.hit_tokens, result.compute_tokens
        assert p == h + c and 0 <= h <= p and h % 128 == 0
```

### 9.5 探测器调用（detector_harness.py 核心）

```
findings = pair_prefix(lv, rv, lbody, rbody, comparison)   # L1/L2/L3
lcf = clock_fields(lbody); rcf = clock_fields(rbody)      # 需 <session_clock> 标签
cf  = pair_clock(lv, rv, lmap[k], rmap[k], lids, rids)
frag = CurrentTokenContentPlugin().analyze_request(
    view, PluginSelection(rule_ids=("T2","T3","T4"), policies_json="[]", budget=budget),
    EvidenceCapabilities(), RunControl(budget))
```

### 9.6 关键原样输出（节选）

```
# 合成校验
assertion_result = ALL_SYNTHETIC_ASSERTIONS_PASS

# 主回放
com.huawei.gtsdata.datalinkpro  N=81 cut=60/21
  mtp_true: full P=3993594 H=3702912 C=290682 rate=92.7213%
com.huawei.procurement.ioc.pur_pias  N=98 cut=73/25
  mtp_true: full P=3992294 H=3673216 C=319078 rate=92.0077%

# pair_prefix（pur_pias）
[376,39]  pair_prefix_count=1  L1 dynamic_remove ptr=['/messages/0/content']  clock_triggered=False
[2923,3112] pair_prefix_count=0

# T3 去重（datalinkpro 1132，修复 JSON 后）
rule result: {'rule_id':'T3','status':'completed','condition':'not_met','coverage':{'checked':59,'eligible':59,'complete':True}}  findings: 0

# T2 候选（datalinkpro 1132）
finding_candidates=9  全部 rule_ids=["T2"] title="内容修改待业务确认" category="optimization_opportunity"
```

---

## 10. 保护核对与未决项

### 10.1 原服务前后对照（只读，未重启）

| 项 | 基线 | 收尾 |
| --- | --- | --- |
| 容器 ID | dac525dc6093…a038e5 | **相同** |
| StartedAt | 2026-11-12T12:49:58.512Z | **相同** |
| RestartCount | 0 | **0** |
| Health / Status | healthy / running | **healthy / running** |
| healthz | `{"status":"alive"}` | **相同** |
| version sha256 | efa8487f…bb3484 | **相同** |
| homepage sha256 | 2bd99d4b…48533 | **相同** |
| 静态资源 | index-CF83EE1c.js `95aa7ee1…a3a1222`、index-B33oT_dk.css `078c8116…874465b7` | 未变 |

- 离线作业容器均为 `--rm`，无 `tokenscope-ds41-offline-*` 残留；未清理任何原服务/输入/历史结果/其他容器。
- 旧 state 未被本任务写入；未以"数据库文件哈希不变"作为强制条件（其他会话的合法变化不归因本任务）。
- 作业资源：单进程串行、每批≤4 条且≤4 MiB、容器 `--cpus=2 --memory=6g --pids-limit=128`，最高 RSS 远低于 5 GiB（样本峰值累计 prompt ~4M token 分片落盘，未常驻全部整数数组）。

### 10.2 本次离线探索**发现**了什么 / **未证明**什么 / 下次只需补什么

**发现（有证据）**

1. 两用户样本内理想命中率都很高（datalinkpro 92.72%、pur_pias 92.01%，B=128，mtp=True）。
2. datalinkpro **全量源 JSON 非法**（`temperature: .1`，2,872/2,872），现有 TokenScope 提取器直接拒收——这是比命中率更紧迫的数据源问题。
3. pur_pias system 会话时钟 `现在是 YYYY-MM-DD HH:MM` 漂移是**真实低复用来源**，现有 L1 `pair_prefix` 能命中（dynamic_remove/timestamp），规范化可降 C 约 7.6%。
4. datalinkpro 身份串漂移（`作战地图…版本-00X`/`Agent`/`草稿态汇总`）**现有 L1 未覆盖**（非 timestamp/path），需启发式探针；规范化收益有限（<1%），因真正分叉更多来自模板/工具集差异。
5. 现有专用 `pair_clock` 依赖显式 `<session_clock>` 标签，本数据为自然语言时间，**未触发**；单请求 T3 去重在 datalinkpro sri=1132 上 `not_met`（无冗余），T2 仅给非结论性 `optimization_opportunity`。

**未证明**

- 未证明与现场 V4.1 部署编码等价（缺官方 V4.1 tokenizer；`<｜System｜>` id 为披露伪造）。
- 未证明真实 KV 命中/时延/吞吐（无部署恢复 trace / cached_tokens / 性能标定）。
- 未证明修改方案"任务无损"（身份/时钟规范化均为**业务语义未验证的反事实**）。
- 未证明这些候选在现有产品自动流程中会被调度（产品未注册 V4.1）。
- 未证明对全量 CSV 的总体命中率（仅连续前段小样本 + 4M token 预算内）。

**下次只需补（最小）**

1. 官方 `DeepSeek-V4.1-Flash` `tokenizer.json`（含 `<｜System｜>` 真实 id）+ 固定 revision/sha256，以把编码等级从 `official_assets_conditional` 升为 `deployment_assets_verified`。
2. 该 appid 的有效 thinking 默认与 `reasoning_effort` 映射的部署确认。
3. datalinkpro 数据源修复 `temperature: .1`（或确认是否为采集序列化 bug），否则产品侧只能持续报 `INVALID_JSON`。
4. 若要评估真实收益：提供部署侧 cached_tokens/恢复 trace 或业务确认身份/时钟规范化语义。

---

## 11. 关键声明

- 本报告为 **B=128 条件下的离线探索与参数敏感性检查**；只有该 CSV **不能**验证实际 NPU/vLLM-Ascend 状态恢复、真实 KV 命中或端到端性能；在 V100 上运行此离线作业也**不能**证明那些行为。
- 所有量化均基于**披露的近似编码**（`official_assets_conditional`）；P/H/C 为整数汇总，`P==H+C` 逐请求断言通过。
- 未执行的项已明确标注（无联合方案、无独立官方 reference 比对、未达业务 SLO 不宣称）。