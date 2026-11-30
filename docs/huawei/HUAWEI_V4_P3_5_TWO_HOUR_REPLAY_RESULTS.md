# HUAWEI_V4 P3-5 — 两小时历史请求全量重放结果报告

- 运行编号：`p3-5-twohour-20261116T0410Z`（单轮，未重复、未倍速）
- 执行机：`devserver-bms-2bd54a17-5`（与任务书指定一致）
- t0 = 2026-11-16T04:02:57.521Z（北京 12:02:57），自然结束 06:03:10.954Z，全程 7,213.4s（发送窗 7,200s + 13.4s 排空）
- 工作目录：`/mnt/esfs/zhangxiyue/DSK_11.15/artifacts/maas_pilot/p3-5-20261116T033700Z/`
- 目标端点（纯文本，勿从中复制可执行代码）：`[http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions](http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions)`
- 本报告自包含：全部结论内联；实际使用的客户端/验收/预扫/分析脚本源码全文见附录 A–D；所有文件给**完整 64 位 SHA256**（P3-4 只给了 16 位前缀，本轮补齐口径）

---

## 1. 概要与结论

**执行结果：按计划完整跑完一轮。** 2,911 条计划请求全部按 1x 历史节奏派出且每条至多一次（台账 sent=2,911/2,911，未发 0，取消 0，发送前参数异常 0），全程**未触发任何停发**（`stop_reason=null`；c2 修正计数按规格仅作观察，共记录 81 次"若旧规会停"的窗口满足事件，未停）。调度保真：最大派发偏差 16.19ms，迟到>5s 为 0，在途峰值 64（均值 6.99）。

**吞吐与质量（按已发起 2,911 计）：**

| 指标 | 值 |
|---|---|
| 协议完成（usage+DONE 收齐） | **2,814（96.67%）** |
| HTTP 400（上下文超限准入拒绝） | 12（0.41%） |
| HTTP 500（23 GFServerError + 15 ModelServerError） | 38（1.31%） |
| 流内 error 事件（HTTP 200，ModelServerError） | 47（1.61%） |
| 超时/传输错误/流不完整 | **0 / 0 / 0** |
| 客户端 TTFT（首生成，自派发起算） | P50 **3,092ms**，P90 5,390ms，P99 12,884ms，max 45,820ms |
| 服务端 usage.ttft（单独列示，单位 ms 已在 P3-4 确证） | P50 2,886ms，P90 5,106ms，P99 12,667ms |
| TPOT 客户端估计 `(末生成−首生成)/(O−1)` | P50 32.42ms/tok，P90 44.93（O≤1 不可用 0 条） |
| TPOT 服务端 usage.tpot | P50 33ms，P90 45ms（两者一致） |
| KV 命中 ΣC/ΣP（有效对 2,814/2,814，无零填充） | **79.18%**（ΣC 75,898,880 / ΣP 95,858,326） |
| 输出 token | ΣO 788,583；峰值 198.4 tok/s（60s 窗）；全程 109.4 tok/s |
| 输入 token | 峰值 26,714 tok/s（60s 窗）；未缓存 U 峰值 8,901 tok/s；ΣU 19,959,446 |
| cap=1024 效应 | O P50=164、均值 280；触顶 1024 共 294 条（10.45%）；finish=length 194；空输出 0 |

**三个核心发现：**

1. **末端长请求突发是唯一的压力/故障源。** 97 条失败中 85 条落在最后 5 分钟窗（t+6,900–7,200s，A 长请求尾部），该窗内在途均值 22.4（其余时段 4–6），派发 104 条仅 19 条当窗完成，完成者 TTFT 呈双峰（P50 2.57s 但 P90 42.1s）。错误本体完整捕获：后端 `ModelServerError: EngineCore encountered an issue`（HTTP 500 15 条 + 流内 47 条），以及网关侧 `GFServerError`（pydantic 校验错误，包着裸 `{'code':500,'message':'Internal Server Error'}`，23 条）。纯速率峰值（42 条/60s，bin52/77）**未**引发错误——触发器是"多条超长 prompt 同时在途"，不是到达率本身。
2. **TTFT 由未缓存规模主导，并发贡献弱。** U–TTFT Spearman ρ=0.58（n=2,814，置换 p=0.0005）；同 U 箱内在途与 TTFT 相关 ρ=0.004–0.212（大 U 箱内近零）。A（P50 3,537ms，req p50 174KB）慢于 B（2,449ms，28KB）主要由体量差解释；TPOT 两者相同（32.3 vs 32.6ms）。
3. **前缀缓存有效但在高压下被挤压。** 全程 79.18%；前缀家族（首 2 消息哈希）128 个 ≥2 成员家族覆盖 1,802 条，首触 CP 0.280 → 后续 0.502（家族内增温）；但 ΣU/5min 冲到 ~0.9–1.0M 的 bin21–22，KV 掉到 0.674/0.640（全程最低），随后恢复；最大家族（119 成员）CP 反而从 0.964 衰减到 0.815。

**回答"是否值得继续"（详见 §7 Q5）：值得**——96.7% 完成、零停发、全字段采集干净、P50/P90 全程稳定（直到末端突发）；需要处置的只有两件事：A 类超长请求（准入 400 + 末端突发的引擎压力）与后端 EngineCore 错误（证据已完整落盘，需 MA 侧排查）。

---

## 2. 执行环境与输入完整性

- 主机 `devserver-bms-2bd54a17-5`，Linux 5.10.0-136 aarch64，Python 3.12.13（`/usr/local/python3.12.13/bin/python3`），单 asyncio 线程客户端。
- 凭据仅经环境变量 `AIGW_API_KEY` 注入（`os.execve` 包装，键值不出现在命令文本/脚本/日志/本报告）。
- 磁盘余量全程 >18TB（最低观察 18.69TB），RSS 峰值 79MB（预算观察制，未触发任何动作）。
- 原始数据**只读**：工作目录内 `selected_requests.jsonl` 与 `data/` 为指向 p3-3 原件的**符号链接**（未复制、未修改），跑前跑后 SHA 全量核验一致：

| 文件 | SHA256（完整） |
|---|---|
| selected_requests.jsonl（2,911 条计划） | d99dbc417dda9b4ad84d35ef6121eddb3c2ccad2e33951019e260511d99c6ba0 |
| data/requests.jsonl（377MB 原始请求） | 3ae777c411e3d115ea255a1869cdb216ca5f1b5060f318526998ab1658e3e6f8 |
| data/request_manifest.jsonl | 64ca8a2c4c3494d84ba76b78e0b37c9a25cf41fa0c1611b2a324f09a839615bb |
| data/dataset_manifest.json | 3c2085a313de62ffa2a275bfca133145ea342f70fe2d71e8e360baeb40f9dbba |
| 恢复包 p3-3 tarball（未解包，仅核验） | 246884d6e83f34345544213f9e66d70b5ee8b707dc67823f9d92ba45c2a259ca |

- 基线脚本（修改基础，拷贝自 p3-4，已核完整 SHA）：`replay_client_v2.py` b5dcd9361f5b476690ca8334ebe9daeb3c1c3d7078f6e5e14db97c41980fd35c；`acceptance_v2.py` b9949e7761bf22669c9d856b645a009cf7a2ff62faf05914b72d2a19738d3d0a；`analyze_p3_4.py` 4a2f7ce159ccb53379b79a28a782911d64e342f8f4643f49836dac4fc904224d；`client_v1_to_v2.diff` 704cefbbb00af78238504c2cc3fe6fdfcf0640bad125c452c0fe75375bffab9f。

- 计划核对（pre_scan.py 全量扫 2,911 条正文）：record_id 唯一；offset ∈ [3.85, 7198.681]s 全在 [0,7200)；A（com.huawei.ucd.uiplus.wa）1,397 = 743(h0)+654(h1)，B（com.huawei.cloud.ioc.global）1,514 = 816+698，与任务书逐时数字一致；selected↔requests↔manifest 链路 0 断链；**发送前参数异常 0 条**（上限适配全部成功：1,190 条无 cap 字段→显式 max_tokens=1024；1,721 条原有 cap 全部 ≥1024 且为单字段，一律取 min 后=1024；两者并存 0 条）。原始模型别名 4 种全部映射 `DeepSeek-V4-Flash`：-128K×1,254、-32K×820、-8K×539、-64K×298。

- 响应身份：2,911/2,911 落点 `X-Modelarts-Instance-Group-Id: cdffa000-828f-4092-b0ae-14221bfacd4d`；2,814 完成行 system_fingerprint `vllm-0.23.0-tp8-ep-7c874ed7`。与 P3-2/P3-3/P3-4 同组（注意：字段相同≠部署未变的证明，仅一致性证据）。

---

## 3. 客户端调整（v2 → v3）

以 P3-4 已验收的 v2 为基线（错误体六态捕获、绝对首生成期限、上传受总限、双时钟、terminal_seq 等修复全部继承），按本轮任务书改七条规则：

| 规则 | v2 行为 | v3 行为 |
|---|---|---|
| R1 阶段 | 预热/测量两段 | 无预热：2,911 条全部测量；旧阶段标签仅存 `source_phase` |
| R2 输出上限 | 原样透传 | 每条适配：有效原上限取 `min(原值,1024)`；单字段沿用该字段；都缺省/null→显式 `max_tokens=1024`；两者并存→两者同取一致有效值；无法构成合法上限→`pre_send_param_anomaly`（列明、不发、不静默丢） |
| R3 普通失败 | 多数触发停发 | 上下文超限 400（含带"model"字样的超限文案）、普通 InvalidParameter、429、5xx、网络/超时、流不完整：记录后继续，不重试不停发 |
| R4 c1/c2/c4 | 在途≥64、迟到>5s、usage 链缺失→停发 | 全部降为观察/告警；c2 修正计数（每个终态入窗、**每个终态都评估**，含成功终态）但**不得停发** |
| R5 c3 收窄 | 宽正则易误伤 | 仅三类停新发：明确鉴权失败（401/403 或明确鉴权错误文本）、明确公共模型不存在/路由无效（上下文超限文案显式排除；旧正则不再匹配普通 InvalidParameter）、采集/写盘损坏（磁盘<1GiB 或 results/events 写失败）；RSS 超预算仅观察 |
| R6 时间线 | 同 | 发送窗 t0+7,200s，全局 t0+9,000s；排空期限 min(停发点+1,800, 全局)；到点未终态→取消并标 `cancelled`（后端状态未知） |
| R7 终态语义 | 同 | `[DONE]` 即终态（不等连接 EOF）；协议完成但无生成→`empty_output` 标记不空等；usage 取**最后一个事件**全量保留、绝不跨块求和；C=0 为有效对 |

采集字段（§7 全量）：派发/连接完成/上传完成/首字节/首生成+类型/首可见/末生成/finish/usage/DONE/终态各自时刻、HTTP 状态、P/C/O、错误与捕获完整度、响应 ID（resp_id、X-Ma-Request-Id、实例组、网关 trace）、原/发正文 sha256、原/有效模型与参数差异、派发时在途与"未首生成在途"。`t_run` 与 `t_request` 双口径分开。实际结果：2,911 行 results.jsonl，每 record_id 恰一行一终态。

源码全文见**附录 A**；v2→v3 统一 diff 另存 `client_v2_to_v3.diff`（SHA 833ceed9990254f16a5168aee00a7a77e43b4f443c487ba1de2d0765a840699f，731 行）。

---

## 4. 离线自检（§5 矩阵）

`acceptance_v3.py`（源码附录 B）：仅回环服务器，不触真实端点、无鉴权、不导入会自动发请求的旧脚本。**126/126 检查全过**，覆盖九组：

1. **c2 计数/窗口不停发**（4 例）：第 20 终态为成功且窗内 5 败→would_trigger 记录在 #20、不停；连败 5→记录在 #5、后续照发；旧失败滑出 20 窗→不触发；10 连败→不停、11 条全派发。
2. **普通失败后独立发送**（12 例）：上下文 400（带 model 字样）/普通 InvalidParameter/429/500/502/504/连接拒绝/首生成超时/读空闲超时/总限超时/流垃圾/EOF 无 DONE → 下一条均独立完成，无一停发。
3. **语义分级**（3 例）：401→停（`c3_auth_http_status`，台账记因）；流内 "Model not exist"→停（`c3_public_model_route`）；普通 InvalidParameter 与带 model 的超限→不停。
4. **错误捕获**（8 例）：CL 完整/分片/chunked/CL:0/200KB 超 64KiB 截断/-close 结尾/RST/正文读超时——HTTP 状态保留、捕获完整度六态标注正确。
5. **期限**（4 例）：心跳与首字节**不**取消绝对首生成期限；DONE 后服务器吊住→终态紧随 DONE（lag<800ms）不等空闲；空协议完成不空等。
6. **计量**（3 例）：双 usage 事件取最后（P=200 非 300）；C=0 有效对；缺 usage→完成、计 bad 对、不停。
7. **写故障**（2 例）：results 写失败→停新发（`c5_write_failure_results`，后续不派发）；inflight.jsonl（非核心）写坏→记录 bug 事件、跑完全程。
8. **上限/参数适配**（17 例）：§4 全部分支含两者并存取一致、无效值→异常且不发（服务器连接数 0）、stream_options 合并不覆盖兄弟键、模型强制映射。
9. **调度**（12 例）：同刻 80 条全派发（在途>64 不停，max_inflight=80）；迟到 8.9s 照发；t0 只设一次；每行恰一终态；超发送窗不派发且台账记因；旧"预热"标签行计入测量；排空期限被全局上限封顶→在途取消为 `cancelled`/后端未知。

**自检中发现并现场修复的缺陷（如实记录，均在测试侧，客户端 v3 无遗留）**：① 验收服务器未先读请求即关闭→Linux 对带未读数据的关闭发 RST，所有用例退化为 ConnectionResetError（补 `drain_request`）；② 响应头构造缺空行终止符导致客户端永远拆不出头（补终止 CRLF）；③ 排空取消用例设计错误（TEST 期限下慢响应先死于首生成超时，无可取消对象；改为 3s 全局上限 + 8s 滴注定速）；④ RST 用例 `TransportSocket.close` 不存在（改 `detach()+os.close`）。修复后全套 126/126。

---

## 5. 重放执行过程

- 04:02:57.521Z t0（`run_start.json`），按计划偏移逐条派发，发送窗 7,200s 内 2,911 条全部派出（`dispatched=sent=2,911`；"sent"口径=HTTP 调用已发起，每行另有 t_connect_done_ms/t_upload_done_ms 为上传证据）。06:02:57 后无新派发，末终态 06:03:10.954Z，`stop_reason=null`，`stop_event.json` 不存在（未发生任何停发）。
- 调度保真：最大 |派发偏差| 16.19ms；迟到>5s 计数 0；在途峰值 64（恰在 OBS_INFLIGHT 观察阈值上，产生 `obs_inflight_ge64` 观察事件，不停发）。
- 观察事件（events.jsonl 291,813 行）：gen:content 190,170、gen:tool 93,101、finish/usage/done 各 2,814（与完成数 1:1，无双计）、http_error 50、error_event 47、c2_would_trigger 1 次（首触发，其余 80 次仅计数）。
- 资源：RSS 峰值 79MB；磁盘最低 18.69TB；无 housekeeping 异常事件（`bug_*` 0 条）。
- 连接建立 P50 23.7ms / max 5,026ms；上传完成 P50 25.3ms / max 5,027ms；最长单请求 189.7s（< 总限 1,800s，未触发任何超时分类——超时/传输/流不完整均为 0）。
- c2 修正计数观察：首满足在 terminal #2,831（t+7,132.7s，fail_streak=5，20 窗 5 败）——即旧规则在本轮会在最后 5 分钟停发；本轮按规格继续，末端 80 条仍照发并采集。

---

## 6. 结果分析（§8 全量）

### 6.1 口径

完成率分母=已发起 2,911（含失败）；TTFT 客户端口径=派发→首生成（含连接+上传）；服务端 `usage.ttft` 单列（单位 ms，P3-4 call2 已确证）；TPOT 客户端=`(t_last_gen−t_first_gen)/(O−1)`（O≤1 不可用，本轮 0 条）；KV 仅用有效对（P>0 整数、0≤C≤P；C=0 有效；无零填充）——本轮 2,814/2,814 有效。req/s 三曲线=计划（按 offset）/已派发/已完成的分箱计数。到达记 U 求和按**派发箱**归属（事后口径，失败行无 usage，已注明）。

### 6.2 主指标

见 §1 表。分维度：

| 维度 | n | 完成 | TTFT P50/P90 (ms) | KV | 备注 |
|---|---|---|---|---|---|
| A 全程 | 1,397 | 1,351 | 3,537 / 5,881 | 81.54% | req p50 174KB |
| B 全程 | 1,514 | 1,463 | 2,449 / 4,927 | 74.55% | req p50 28KB |
| 第 1 小时 | 1,559 | 1,549 | 3,178 / 5,600 | 79.19% | 旧"预热"窗，本轮已计入测量 |
| 第 2 小时 | 1,352 | 1,265 | 3,010 / 5,183 | 79.16% | 末端错误集中在此 |

TPOT 按 A/B 几乎一致（32.3/32.6ms P50）——A 慢在首生成前（预填充），不在解码。首生成类型 2,814/2,814 为 content（无 reasoning 先行）。O 分布：P50 164 / 均值 280 / P90=1024；触顶 294（10.45%）；finish_reason：tool_calls 1,345、stop 1,275、length 194（截断占比 6.9% 完成行）、失败 97 条无 finish。

### 6.3 速率与 token 曲线

- req/s：计划峰 42 条/60s（bin52、bin77 各 42/41，1s 峰 5）；派发峰=计划峰（1:1 保真）；完成峰 65 条/60s、62 条/1s（末端排空瞬时聚簇——长请求集中在窗尾终态）。
- 输入 token：峰 26,714 tok/s（60s）；U 峰 8,901 tok/s；ΣP 95.86M、ΣU 19.96M。
- 输出：峰 198.4 tok/s，全程 109.4 tok/s（ΣO 788,583 / 7,201s 完成口径）。输出远低于输入——与 cap=1024 及历史短输出分布一致（历史 completion A p50=201 / B p50=141）。

### 6.4 §8.3 高压段（按本轮实际 2,911 重算，非旧 42/72 估计）

| 排序键 | 峰窗（t 秒） | 峰值 | 同窗表现 |
|---|---|---|---|
| 计划到达 | bin52 (3,120–3,180s)、bin77、bin5 | 42、41、40 条/60s | 无错误聚集；TTFT 正常段 |
| U 到达 | bin42、bin49、bin30 | 534,040、484,443、370,164 tok/60s | TTFT 抬升但无错误 |
| 输出负担 | bin36、bin41、bin56 | 11,907、11,535、11,403 tok/60s | 无异常 |
| 在途 | bin118 (7,080–7,140s)、117、116 | 59、33、18 | **错误爆发窗**（85/97 条失败所在） |

条件对比（U 箱 × 在途箱，n 如列）：

| U 箱 | 在途 0–8 P50/P90 | 在途 8–32 P50/P90 |
|---|---|---|
| 0–8K (n=1,485/750) | 2,572 / 4,314 ms | 3,017 / 4,746 ms |
| 8–30K (310/148) | 3,777 / 5,980 | 4,200 / 5,933 |
| 30–80K (63/30) | 7,675 / 9,687 | 7,262 / 10,203 |
| >80K (20/8) | 15,161 / 18,098 | 16,243 / 19,649 |

- U–TTFT：ρ=0.58，p=0.0005（n=2,814）；在途–TTFT 全程 ρ=0.174，同 U 箱内 0.212/0.212/**0.004/0.048**（U 越大箱内在途越不相关）。
- **pre/peak/post**（在途峰 bin118：pre=bin117 33 在途 → peak 59 → post=bin119 收尾）：错误聚集从 bin116 抬升、bin118-119 达峰，随发送窗关闭排空；TTFT 完成行双峰（快 2.5s / 慢尾 42s P90）。
- 失败时间分布：97 条中 85 条在 bin23（t+6,900–7,200s）；此前 12 条 400 均匀散布（t+336 → +7,100s）。

### 6.5 前缀家族（首 2 消息哈希，按 appid 分组）

128 个 ≥2 成员家族、1,802 条成员（占 62%）。124 个有 ≥2 完成行家族聚合：首触 CP 0.280 → 后续 0.502；TTFT 3,766 → 4,005ms（本轮 KV 全程已温，家族内未见首轮那种 22s→9.7s 的陡降）。最大家族 119 成员（112 完成）：CP 0.964 → 0.815（衰减）、TTFT 4,280 → 5,128ms——高压末端并发长 prompt 对最热前缀也有挤压。

### 6.6 KV 压力

5 分钟 KV 最低两窗 bin21（0.674）、bin22（0.640）恰为本轮 ΣU/5min 最高段（0.99M / 0.91M tok）——未缓存洪峰压低命中，随后 bin23 回 0.825（但该窗错误爆发，说明 bin23 的故障非缓存直接所致）。C=0 共 889 条（B 551 / A 338），其特征为小请求（req p50 7.6KB、U p50 1,768 tok）——短且前缀不重复的请求基本无缓存收益。

### 6.7 问题表（97 条失败，全量另见 per_request_p3_5.tsv 与 analysis_p3_5_out.json.failures.detail_table）

根因归类映射：client=客户端错误；network=传输层（拒绝/重置/上传停滞）；url_gateway=非 5xx HTTP 拒绝（网关准入）；backend=5xx HTTP、流内 error、流不完整；非 upload 超时=后端或网络不明；cancelled=采集截止。本轮实际分布：**url_gateway 12（全部 400 上下文超限：prompt_tokens+1024>133,072，与 P3-4 确证的准入规则一致，错误体 12/12 完整捕获）；backend_via_gateway 38（500：23 GFServerError=网关把裸 vLLM 500 体喂给 pydantic 校验失败的包装错误，15 ModelServerError=HTTP 侧 EngineCore）；backend_service 47（HTTP 200 流内 ModelServerError EngineCore）**。客户端/网络/超时/取消：0。时间聚集：末端 5 分钟 85 条（B 49、A 36），该窗派发 104 完成 19。

| t(s) | app | 状态/HTTP | 归类 | 错误摘要(≤70字) | 捕获 |
|---|---|---|---|---|---|
| 335.7 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 1018.3 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 1161.5 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 1190.4 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 1318.2 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 2977.6 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 3011.2 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 3056.6 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 3238.5 | B | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 3269.7 | B | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 3679.4 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 4976.9 | A | http_error/400 | url_gateway | {"error":{"code":"InvalidParameter","type":"invalid_request_error","me | complete |
| 6943.0 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6949.8 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6952.8 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6953.1 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6953.9 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6958.8 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6963.0 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6963.5 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6963.7 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6968.9 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6969.6 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6971.3 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6975.1 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6982.2 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6988.5 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6992.7 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6994.4 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 6995.6 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7002.5 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7003.5 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7005.4 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7018.5 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7019.6 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7025.8 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7027.1 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7029.0 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7033.9 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7033.9 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7040.3 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7047.7 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7053.5 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7054.1 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7054.5 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7056.9 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7058.1 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7063.5 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7063.5 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7068.1 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7068.7 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7071.5 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7071.8 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7076.4 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7077.1 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7077.2 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7077.5 | A | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7078.4 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7080.6 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7083.2 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7084.6 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7084.8 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7087.5 | B | api_error/200 | backend_service | {"code": "ModelServerError", "type": "internal_server_error", "message | - |
| 7089.1 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7090.7 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7093.1 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7094.0 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7096.7 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7103.3 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7109.6 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7109.6 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7110.1 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7113.4 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7116.7 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"ModelServerError","type":"internal_server_error","me | complete |
| 7125.9 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7132.1 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7138.6 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7143.0 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7144.4 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7153.2 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7153.5 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7153.5 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7168.3 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7168.7 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7172.8 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7173.3 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7175.5 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7176.2 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7176.3 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7180.3 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7183.1 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7184.0 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7188.3 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7191.7 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7195.8 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7198.2 | A | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |
| 7198.7 | B | http_error/500 | backend_service_via_gateway | {"error":{"code":"GFServerError","type":"internal_server_error","messa | complete |

---

## 7. 五问回答（§9）

**Q1 复用价值多大？**
- 事实：全程 ΣC/ΣP=79.18%（A 81.54% / B 74.55%）；家族内首触 0.280→后续 0.502；C=0 占完成 31.6%（889 条，几乎全为小请求）。
- 解释：引擎前缀缓存在本负载上收益显著且家族内可增温；小而离散的请求无缓存收益属正常。
- 反例：最热家族 CP 0.964→0.815 衰减、bin21–22 全局 KV 掉到 0.64——高压未缓存洪峰会挤压缓存；79% 命中不能外推到更高 U 洪峰。
- 下一步：按家族测算"可承诺复用率"；对 >30K U 请求评估显式前缀缓存/准入分档。

**Q2 高压段表现如何？**
- 事实：42 条/60s 的纯速率峰（bin52/77）零错误；唯一故障窗是末端长请求突发（在途 59–64、U 洪峰），85/97 失败集中于此；TTFT P99 12.9s 全程、末端完成行 P90 42.1s 双峰。
- 解释：1x 调度保真无问题；退化由"多条超长 prompt 同时在途"驱动（U 主导 TTFT ρ=0.58；同 U 箱在途贡献近零），且表现为后端 EngineCore 错误而非排队超时。
- 反例：在途 64 峰值本身未引起停发或超时——在途高不必然故障；40K+ 大 U 请求在非突发窗也 15–19s P50 完成而不报错。
- 下一步：对 >80K U 请求设并发闸（如 ≤4）或错峰；与 MA 侧联合定位 EngineCore 报错（本报告错误体与 trace ID 已完整落盘）。

**Q3 KV 是否承压/是否成为瓶颈？**
- 事实：KV 随 ΣU/5min 洪峰降到 0.64（bin21–22，~1M tok/5min），可恢复；小时级 79.19/79.16 持平。
- 解释：承压表现是命中率暂时回落，不是故障；bin23 错误爆发时 KV 已回到 0.825——KV 不是该故障直接原因。
- 反例：无缓存（C=0）的 889 条照样正常完成——KV 未命中不致失败。
- 下一步：监控口径建议加"5 分钟 ΣU vs KV"联动告警；预算高复用前缀的驻留。

**Q4 XPYD（B）是否瓶颈？**
- 事实：B TTFT P50 2,449ms < A 3,537ms；TPOT 两者持平；B KV 74.55% < A 81.54%（B 请求小、离散，C=0 中 B 占 551）；末端窗 B 失败 49 ≈ A 36，错误同源。
- 解释：B 无独立瓶颈——更快是因为输入小；末端故障对 A/B 无差别，属引擎/网关侧。
- 反例：B 在 bin23 失败数（49）反超 A（36），若只看该窗会误判"B 更脆"；归因要看请求体量（该窗 A/B 都是大 prompt）。
- 下一步：B 无需单独处置；关注其小请求的缓存无效是否值得前缀归一。

**Q5 是否值得继续？**
- 事实：96.67% 完成、0 停发、0 超时/传输错误、全字段采集完整、除末端窗外 P50/P90 全程稳定（小时间 3.18/3.01s P50）。
- 解释：链路（客户端-网关-引擎）在本负载主体下稳定；两个待办明确且都有证据链：A 超长请求处置（12 条准入 400 + 末端突发源）、EngineCore 错误的后端排查。
- 反例：末端 5 分钟 82% 失败率（85/104）说明不处置长请求突发就放大流量会重现。
- 下一步：建议继续；下一轮（如做）加长请求并发闸、保留 c2 观察口径、把 GFServerError 的 pydantic 包装缺陷反馈网关侧。

---

## 8. 限制与注意

1. 无历史 TTFT/KV 基线（manifest 仅 completion 统计），一切对比为重放内部口径；cap=1024 改变了 O 分布，O/长度截断不可与历史 completion 直接对比。
2. 单轮、单日、单一计划峰值——结论限于该流量形状；高压结论来自计划自身的末端突发，非外加床位。
3. TTFT 客户端口径含连接+上传（P50 连接 23.7ms，影响可忽略但口径不同）；服务端 ttft 单列未合并。
4. U 到达按派发箱事后归属（失败行无 usage）；failed 行 token 规模以 req_bytes 侧证（末端失败 p50 129KB vs 同窗完成 77KB）。
5. "at least 67,537"（P3-4）是下界非精确值；本轮 12 条 400 与该准入规则（prompt+1024>133,072）完全吻合，无反例。
6. 部署一致性仅由落点头/指纹支持（同字段≠未变更证明）。

## 9. 自检清单（交付前）

- [x] 单轮执行，未自动二跑/倍速
- [x] 每 record_id 至多一次（2,911/2,911，台账全 sent）
- [x] 无重试/无重定向跟随（裸 socket 单连接）
- [x] 自检 126/126 后才开跑；TEST 模式关闭（生产期限 15/180/120/1800 全程生效）
- [x] 未预热、未探活；凭据仅环境变量
- [x] 原始数据/旧脚本/旧日志未改动（前后 SHA 全量一致）
- [x] 截断如实标注（error_body 六态；finish=length 计数）；无"截断当完整"
- [x] 报告无业务正文/个人信息/凭据；错误体仅引结构与 message 类型文本
- [x] 全部文件 64 位 SHA256（§2 与下表）；结论全部内联
- [x] 完整现场路径已告知（见文末）

**产物 SHA256（完整）：**

| 文件 | SHA256 |
|---|---|
| replay_client_v3.py | 5ef48eb1635155a4bc99f6c4e2ea9da02a80e30c7e1665f3e3c4e3543301473a |
| acceptance_v3.py | 67dda4b670500c00e218c6638327f43b494cf966372ec4f58e3212bbd35fee73 |
| pre_scan.py | 6fad6c2eed904be933b1807606ba2cfb26078c050363abd66d57cd203db522ef |
| analyze_p3_5.py | d5f13cab30f367d12b2c6ef7c2f6a9b9a7f34cc3232d01930bd9a326cb21bdfa |
| client_v2_to_v3.diff | 833ceed9990254f16a5168aee00a7a77e43b4f443c487ba1de2d0765a840699f |
| acceptance_v3_out.json | f5bc782acb0d4fc6cd9b80d3b47659b75ea4b0e986869a9dc29a10860b202fce |
| pre_scan_out.json | 8b10c16b1ab51d012d3862f831438c1b3a6d3d56bdea5ae8c7fa320ce59b9108 |
| run_start.json | 2fb213924df4f0300c727e059550c80b0b6bfb530898e9102fe4fb12a05d7092 |
| results.jsonl | 8b7b871b4d1e5cfcc2460282c33fe2ba506cbb197d5e8739a225c3182a3bd42b |
| events.jsonl | ecf93ab57d703a3e29305034f8467ed083664f64e7e7877f010f0766eeac6ec5 |
| inflight.jsonl | 5a18918f0e3f215b08c30d50cf5d84f8c1913211b1940211fbc1a45f15108645 |
| plan_ledger.jsonl | 55014365604d5a5f4b705891b0043feb39b497d2d761175280304a1a8ceb4ee7 |
| run_final_state.json | 2ced7c8c0f61ac7af72cd09f2f271f0710d60bdf8ac60d137e9c37d30c7ff08c |
| progress.json（末次快照） | 9fe76ca1f998bc6c0b3a2a486f1f12d1644861f200514f88fcfa99f1cbe23f68 |
| analysis_p3_5_out.json | b282810f0fb3f05744d6c66c5c32d82252bd7e054a3ff8e9f8670400b45aa902 |
| per_request_p3_5.tsv | faf6daa29611f540fa6a37b203940755fe48d88f210a1ff31915ecba6a10fff8 |
| run_stdout.log（空） | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 |

---


### 附录 A 客户端 v3 源码（replay_client_v3.py，全文）

```python
#!/usr/bin/env python3
"""P3-5 two-hour full replay client (v3) — built from P3-4 replay_client_v2.py
(SHA256 b5dcd9361f5b476690ca8334ebe9daeb3c1c3d7078f6e5e14db97c41980fd35c,
verified before copy; v2 fixes for error-body capture / first-gen deadline /
upload bound / dual clocks are inherited unchanged where not restated).

P3-5 rule changes vs v2 (per P3-5 spec, overriding P3-3/P3-4 protections):
 R1 NO warmup: all 2,911 planned records are measurement; old phase label is
    kept only as source_phase.
 R2 Output cap adaptation per request: effective cap = min(original valid cap,
    1024); single-field originals keep that field; both absent/null -> explicit
    max_tokens=1024; both present -> both set to the same effective value;
    records that cannot form a legal cap become pre_send_param_anomaly (never
    silently dropped, never sent unconstrained).
 R3 Ordinary failures (context-limit 400 incl. any 'model'-worded limit text,
    plain InvalidParameter, 429, 5xx, network/timeout, incomplete streams)
    NEVER stop the run and never retry.
 R4 c1 (inflight 64 / late>5s) and c4 (usage-chain) stops REMOVED ->
    observation/warning only. c2 window kept with corrected semantics (every
    terminal counted, evaluation on every terminal incl. successes) but
    stop-capable: NO — c2 may not stop; first would-trigger recorded.
 R5 c3 fatal narrowed: clear auth failure (401/403 or explicit auth error) or
    clear public model-not-exist / route-invalid (context-limit texts excluded)
    or collection/write failure (disk <1GiB or results/events write error).
    RSS over budget -> observation only.
 R6 send_end = t0+7200s (no new dispatch after), global_end = t0+9000s;
    drain deadline = min(stop+1800, global_end); at drain deadline remaining
    in-flight are cancelled (backend state unknown).
 R7 DONE ends the request (no wait for connection EOF); empty protocol
    completion without generation -> empty_output flag; usage final event kept
    in full, never summed across chunks; C=0 valid; missing P/C observed only.

Import-safe; single asyncio thread; one connection per request; no retry, no
redirect following (raw socket), no auto-warmup probes.
"""
import asyncio, hashlib, json, os, re, signal, sys, time
from urllib.parse import urlparse

P3_DIR = os.environ.get("P3_DIR", "")
URL = os.environ.get("P3_URL", "[http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions](http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions)")
API_KEY = os.environ.get("AIGW_API_KEY", "")
MODEL_TARGET = "DeepSeek-V4-Flash"
CAP_MAX = 1024
TEST = os.environ.get("P3_TEST_MODE") == "1"

T_CONNECT, T_FIRST, T_IDLE, T_TOTAL = 15.0, 180.0, 120.0, 1800.0
T_SEND_WINDOW, GLOBAL_END_S, DRAIN_MAX = 7200.0, 9000.0, 1800.0
OBS_INFLIGHT, OBS_LATE_S = 64, 5.0            # observation thresholds only (R4)
FAIL_STREAK, WINDOW_N, WINDOW_FAIL = 5, 20, 5  # c2 observation semantics (R4)
ERR_BODY_CAP = 64 * 1024
DISK_MIN_BYTES = 1 << 30
if TEST:
    T_CONNECT, T_FIRST, T_IDLE, T_TOTAL = 2.0, 2.0, 2.0, 8.0
    T_SEND_WINDOW, GLOBAL_END_S, DRAIN_MAX = 6.0, 14.0, 4.0

# R5: fatal public model/route patterns — NARROW, and context-limit texts guard
CTX_LIMIT_RE = re.compile(
    r"(maximum context length|context length is|exceed\w* the context|reduce the length|"
    r"input tokens|prompt tokens|token limit|too long)", re.I)
PUBLIC_FATAL_RE = re.compile(
    r"(model\s+not\s+exist|model\s+does\s+not\s+exist|model\s+.{0,20}not\s+found|"
    r"no\s+route|route\s+.{0,20}(not\s+exist|not\s+found|invalid)|unknown\s+model|"
    r"invalid\s+model\b)", re.I)
AUTH_RE = re.compile(r"(unauthorized|invalid\s+.{0,20}api\s*key|authentication|forbidden)", re.I)

_u = urlparse(URL)
HOST, PORT, PATH = _u.hostname, _u.port or 80, _u.path
if TEST and not HOST.startswith("127."): sys.exit("test mode refuses non-loopback host")

def mono(): return time.monotonic()
def wall(): return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + (".%03dZ" % (int(time.time() * 1000) % 1000))

# ---------------------------------------------------------------- stream parser (unchanged from v2, verified against P3-2/P3-4 captures)
class SSEChunker:
    """Incremental chunked-transfer decoder + SSE event splitter. The final
    `data: [DONE]` event is terminated by the HTTP chunk boundary (terminal
    chunk 0), not by a trailing blank line — pending body bytes are flushed at
    the terminal chunk / EOF."""
    def __init__(self):
        self.raw = b""; self.state = 0
        self.need = 0; self.body = bytearray(); self.done_frame = False
    def _split(self):
        out = []
        while True:
            j = self.body.find(b"\n\n"); k = -1
            if j < 0:
                k = self.body.find(b"\n\r\n")
                if k < 0: break
                ev, self.body = bytes(self.body[:k]), self.body[k + 3:]
            else:
                ev, self.body = bytes(self.body[:j]), self.body[j + 2:]
            if ev.strip(): out.append(ev)
        return out
    def feed(self, data):
        self.raw += data
        while True:
            if self.state == 0:
                i = self.raw.find(b"\r\n")
                if i < 0: break
                line = self.raw[:i]; self.raw = self.raw[i + 2:]
                try: n = int(line.split(b";")[0].strip() or b"0", 16)
                except ValueError: n = 0
                if n == 0:
                    self.done_frame = True; break
                self.need = n; self.state = 1
            elif self.state == 1:
                take = min(self.need, len(self.raw))
                self.body += self.raw[:take]; self.raw = self.raw[take:]; self.need -= take
                if self.need == 0: self.state = 2
                elif not self.raw: break
            else:
                if len(self.raw) < 2: break
                self.raw = self.raw[2:]; self.state = 0
        out = self._split()
        if self.done_frame and self.body:
            rest, self.body = bytes(self.body), bytearray()
            if rest.strip(): out.append(rest)
        return out
    def flush(self):
        if self.body:
            rest, self.body = bytes(self.body), bytearray()
            if rest.strip(): return [rest]
        return []

def classify_event(ev_bytes):
    lines = [l.rstrip("\r") for l in ev_bytes.decode("utf-8", "replace").split("\n") if l.strip()]
    if not lines: return {"kind": "empty"}
    if any(l.startswith(":") for l in lines) and not any(l.startswith("data:") for l in lines):
        return {"kind": "comment"}
    datas = [l[5:].lstrip(" ") for l in lines if l.startswith("data:")]
    if not datas: return {"kind": "non_data", "raw": lines[0][:120]}
    payload = "".join(datas)
    if payload.strip() == "[DONE]": return {"kind": "done"}
    try: obj = json.loads(payload)
    except Exception as e: return {"kind": "unparseable", "err": str(e)[:100], "raw": payload[:160]}
    rec = {"kind": "other"}
    if isinstance(obj.get("error"), (dict, str)):
        rec["kind"] = "error_event"; rec["error"] = obj["error"]; return rec
    gen = []
    for c in obj.get("choices") or []:
        d = c.get("delta") or {}
        if d.get("role"): rec["role"] = d["role"]
        ct = d.get("content")
        if isinstance(ct, str) and ct: gen.append(("content", ct))
        rc = d.get("reasoning_content", d.get("reasoning"))
        if isinstance(rc, str) and rc: gen.append(("reasoning", rc))
        for t in (d.get("tool_calls") or []):
            fn = t.get("function") or {}
            if fn.get("name") or fn.get("arguments"):
                gen.append(("tool", (fn.get("name") or "") + str(fn.get("arguments") or "")[:40]))
        if c.get("finish_reason"): rec["finish_reason"] = c["finish_reason"]
    if gen: rec["generated"] = gen
    if obj.get("usage") is not None: rec["usage"] = obj["usage"]
    if obj.get("system_fingerprint"): rec["system_fingerprint"] = obj["system_fingerprint"]
    if obj.get("id"): rec["resp_id"] = obj["id"]
    if obj.get("model"): rec["resp_model"] = obj["model"]
    if gen: rec["kind"] = "gen"
    elif rec.get("finish_reason"): rec["kind"] = "finish"
    elif rec.get("usage") is not None: rec["kind"] = "usage"
    elif rec.get("role"): rec["kind"] = "role"
    return rec
# ---------------------------------------------------------------- error body framing (unchanged from v2, incl. 64KiB cap + completeness states)
async def read_error_body(reader, first_chunk, hdrs, dl_total):
    cap = ERR_BODY_CAP
    buf = bytearray(first_chunk[:cap])
    async def rd(limit_s):
        try:
            return await asyncio.wait_for(reader.read(65536), max(0.001, limit_s))
        except (asyncio.TimeoutError, TimeoutError):
            return None
        except (ConnectionError, OSError):
            return b""
    te = "chunked" in (hdrs.get("transfer-encoding") or "").lower()
    cl_raw = hdrs.get("content-length")
    declared = int(cl_raw) if cl_raw and cl_raw.isdigit() else None
    if te:
        framing = "chunked"
        raw = bytes(buf); kept = bytearray(); total = 0
        while True:
            i = raw.find(b"\r\n")
            if i < 0:
                data = await rd(min(T_IDLE, dl_total - mono()))
                if data is None or data == b"":
                    return {"status": ("read_timeout_partial" if data is None else "eof_partial"),
                            "kept": bytes(kept), "declared_len": None,
                            "framing": framing, "read_bytes": total}
                raw += data; continue
            try: n = int(raw[:i].split(b";")[0].strip() or b"0", 16)
            except ValueError:
                return {"status": "protocol_anomaly", "kept": bytes(kept),
                        "declared_len": None, "framing": framing, "read_bytes": total}
            raw = raw[i + 2:]
            while len(raw) < n + 2:
                data = await rd(min(T_IDLE, dl_total - mono()))
                if data is None or data == b"":
                    return {"status": ("read_timeout_partial" if data is None else "eof_partial"),
                            "kept": bytes(kept), "declared_len": None,
                            "framing": framing, "read_bytes": total}
                raw += data
            total += n
            take = min(n, cap - len(kept))
            if take > 0: kept += raw[:take]
            raw = raw[n + 2:]
            if n == 0:
                break
            if mono() > dl_total:
                return {"status": "read_timeout_partial", "kept": bytes(kept),
                        "declared_len": None, "framing": framing, "read_bytes": total}
        st = "complete" if total <= cap else "truncated_over_cap"
        return {"status": st, "kept": bytes(kept), "declared_len": total,
                "framing": framing, "read_bytes": total}
    if declared is not None:
        framing = "content-length"
        if declared == 0:
            return {"status": "declared_empty", "kept": b"", "declared_len": 0,
                    "framing": framing, "read_bytes": len(buf)}
        received = len(buf)
        while received < declared:
            data = await rd(min(T_IDLE, dl_total - mono()))
            if data is None:
                return {"status": "read_timeout_partial", "kept": bytes(buf),
                        "declared_len": declared, "framing": framing, "read_bytes": received}
            if data == b"":
                return {"status": "eof_partial", "kept": bytes(buf),
                        "declared_len": declared, "framing": framing, "read_bytes": received}
            received += len(data)
            room = cap - len(buf)
            if room > 0: buf += data[:room]
        st = "complete" if declared <= cap else "truncated_over_cap"
        return {"status": st, "kept": bytes(buf), "declared_len": declared,
                "framing": framing, "read_bytes": received}
    framing = "close_delimited"
    received = len(buf)
    while True:
        data = await rd(min(T_IDLE, dl_total - mono()))
        if data is None:
            return {"status": "read_timeout_partial", "kept": bytes(buf),
                    "declared_len": None, "framing": framing, "read_bytes": received}
        if data == b"":
            break
        received += len(data)
        room = cap - len(buf)
        if room > 0: buf += data[:room]
    st = "complete" if received <= cap else "truncated_over_cap"
    return {"status": st, "kept": bytes(buf), "declared_len": received,
            "framing": framing, "read_bytes": received}

# ---------------------------------------------------------------- output-cap adaptation (R2)
def _valid_cap(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0

def adapt_output_cap(body):
    """Returns (ok, info). Mutates body in place only when ok. info carries the
    original fields, the effective cap and the fields written."""
    mt = body.get("max_tokens", None)
    mc = body.get("max_completion_tokens", None)
    info = {"orig_max_tokens": mt, "orig_max_completion_tokens": mc,
            "cap_fields_set": [], "effective_cap": None, "anomaly": None}
    mt_present, mc_present = ("max_tokens" in body and mt is not None), ("max_completion_tokens" in body and mc is not None)
    mt_valid, mc_valid = _valid_cap(mt), _valid_cap(mc)
    invalid_fields = [k for k, v, p in (("max_tokens", mt, mt_present), ("max_completion_tokens", mc, mc_present))
                      if p and not _valid_cap(v)]
    if mt_present and not mt_valid and not mc_present:
        info["anomaly"] = f"max_tokens present but invalid: {mt!r}"; return False, info
    if mc_present and not mc_valid and not mt_present:
        info["anomaly"] = f"max_completion_tokens present but invalid: {mc!r}"; return False, info
    if mt_present and not mt_valid and mc_present and not mc_valid:
        info["anomaly"] = f"both cap fields invalid: max_tokens={mt!r}, max_completion_tokens={mc!r}"; return False, info
    if mt_present and mc_present:
        base = min(v for v in (mt, mc) if _valid_cap(v))       # at least one valid here
        eff = int(min(base, CAP_MAX))
        body["max_tokens"] = eff; body["max_completion_tokens"] = eff
        info["cap_fields_set"] = ["max_tokens", "max_completion_tokens"]; info["effective_cap"] = eff
        if invalid_fields: info["anomaly_overridden_invalid"] = invalid_fields
        return True, info
    if mt_present:
        eff = int(min(mt, CAP_MAX)); body["max_tokens"] = eff
        info["cap_fields_set"] = ["max_tokens"]; info["effective_cap"] = eff; return True, info
    if mc_present:
        eff = int(min(mc, CAP_MAX)); body["max_completion_tokens"] = eff
        info["cap_fields_set"] = ["max_completion_tokens"]; info["effective_cap"] = eff; return True, info
    body["max_tokens"] = CAP_MAX
    info["cap_fields_set"] = ["max_tokens"]; info["effective_cap"] = CAP_MAX
    info["note"] = "no original cap field -> explicit max_tokens=1024"
    return True, info

def adapt_body(src_body):
    """§4 adaptations applied in order: model map -> stream+include_usage
    (merge, never override sibling stream_options keys) -> output cap (R2).
    Returns (ok, body, capinfo); body usable only when ok."""
    body = dict(src_body)
    body["model"] = MODEL_TARGET
    body["stream"] = True
    so = body.get("stream_options")
    body["stream_options"] = {**(so if isinstance(so, dict) else {}), "include_usage": True}
    ok, capinfo = adapt_output_cap(body)
    return ok, body, capinfo

# ---------------------------------------------------------------- run state
REQ_FD = None
REG = set()
T0 = None
S = None
F_RES = F_EVT = F_INF = None

def new_state(run_id, plan_n):
    global S
    S = {"run_id": run_id, "next": 0, "inflight": 0, "max_inflight": 0,
         "dispatched": 0, "sent": 0,
         "term_seq": 0, "term_ok": 0, "term_fail": 0, "cancelled": 0,
         "pre_send_anomaly": 0,
         "fail_streak": 0, "last20": [],
         "c2_would_trigger_count": 0, "c2_would_trigger_first": None,
         "obs_inflight_warned": False, "late_over_5s": 0, "max_late_s": 0.0,
         "usage_pair_ok": 0, "usage_pair_bad": 0, "truncated_len": 0,
         "empty_out": 0, "max_dev_ms": 0.0,
         "stop_new": False, "stop_reason": None, "stop_t": None,
         "drain_deadline": None, "plan_n": plan_n, "no_gen_set": set()}
    return S

def log_evt(record_id, kind, raw, t_req_ms=None):
    F_EVT.write(json.dumps({
        "t_run_s": round(mono() - T0, 3) if T0 is not None else None,
        "t_req_ms": round(t_req_ms, 3) if t_req_ms is not None else None,
        "rid": record_id, "k": kind, "raw": raw}, ensure_ascii=False) + "\n")

def stop_new_requests(reason, evidence):
    if S["stop_new"]: return
    S["stop_new"] = True; S["stop_reason"] = reason; S["stop_t"] = mono() - T0
    S["drain_deadline"] = min(S["stop_t"] + DRAIN_MAX, GLOBAL_END_S)   # relative seconds
    snap = {"reason": reason, "evidence": evidence, "t_rel_s": round(S["stop_t"], 3),
            "wall_utc": wall(), "dispatched": S["dispatched"], "sent": S["sent"],
            "not_sent": S["plan_n"] - S["dispatched"], "inflight": S["inflight"]}
    if F_EVT is not None:
        try: F_EVT.flush()
        except Exception: pass
    try:
        json.dump(snap, open(os.path.join(P3_DIR, "stop_event.json"), "w"), indent=2, ensure_ascii=False)
    except Exception as e:
        print("FATAL: cannot write stop_event.json:", repr(e), file=sys.stderr, flush=True)
    log_evt(None, "stop_new", json.dumps(snap, ensure_ascii=False)[:400])

def write_result(st):
    """Core collection write. Failure here = collection corruption -> stop (R5)."""
    try:
        F_RES.write(json.dumps(st, ensure_ascii=False) + "\n")
    except Exception as e:
        stop_new_requests("c5_write_failure_results", {"err": repr(e)[:200], "record_id": st.get("record_id")})

def record_terminal(st):
    if st.get("_recorded"): return
    st["_recorded"] = True
    status = st.get("status", "transport_error")
    S["term_seq"] += 1
    st["terminal_seq"] = S["term_seq"]
    st["t_terminal_run_s"] = round(mono() - T0, 3)
    S["inflight"] -= 1
    if st["record_id"] in S["no_gen_set"]:
        S["no_gen_set"].discard(st["record_id"])
    if status == "pre_send_param_anomaly":
        S["pre_send_anomaly"] += 1
        write_result(st); return
    write_result(st)
    if status == "cancelled":
        S["cancelled"] += 1
        return
    if status == "completed":
        S["term_ok"] += 1; S["fail_streak"] = 0
        S["last20"].append(True)
        if len(S["last20"]) > WINDOW_N: S["last20"].pop(0)
        u = st.get("usage_final") or {}
        pt, ct = u.get("prompt_tokens"), (u.get("prompt_tokens_details") or {}).get("cached_tokens")
        if isinstance(pt, int) and pt > 0 and isinstance(ct, int) and 0 <= ct <= pt:
            S["usage_pair_ok"] += 1
        else:
            S["usage_pair_bad"] += 1                     # observation only (R4: no c4 stop)
    else:
        S["term_fail"] += 1; S["fail_streak"] += 1
        S["last20"].append(False)
        if len(S["last20"]) > WINDOW_N: S["last20"].pop(0)
    # R4: c2 semantics evaluated on EVERY terminal (incl. success), stop-capable: NO
    fails_in_win = S["last20"].count(False)
    if S["fail_streak"] >= FAIL_STREAK or (len(S["last20"]) >= WINDOW_N and fails_in_win >= WINDOW_FAIL):
        S["c2_would_trigger_count"] += 1
        if S["c2_would_trigger_first"] is None:
            S["c2_would_trigger_first"] = {
                "t_rel_s": round(mono() - T0, 3), "terminal_seq": st["terminal_seq"],
                "fail_streak": S["fail_streak"], "last20_len": len(S["last20"]),
                "last20_fails": fails_in_win, "record_id": st.get("record_id"),
                "note": "P3-5: c2 observation only — run continues by design"}
            log_evt(None, "c2_would_trigger", json.dumps(S["c2_would_trigger_first"])[:300])
    if st.get("finish_reason") == "length": S["truncated_len"] += 1
    if st.get("empty_output"): S["empty_out"] += 1

# ---------------------------------------------------------------- per request
def process_events(st, flow, events, t_disp):
    for ev in events:
        st["events"] += 1
        tr = round((mono() - t_disp) * 1000, 3)
        c = classify_event(ev)
        if c.get("resp_id"): flow["resp_ids"].add(c["resp_id"])
        if c.get("system_fingerprint"): flow["sysfp"].add(c["system_fingerprint"])
        k = c["kind"]
        if k == "done":
            flow["t_done"] = tr; log_evt(st["record_id"], "done", "[DONE]", tr)
            st.update(status="api_error" if flow["err_event"] else "completed")
            return "done"                                       # R7: DONE ends request
        if k == "error_event":
            flow["err_event"] = c["error"]
            st.update(status="api_error", error=json.dumps(c["error"], ensure_ascii=False)[:300])
            log_evt(st["record_id"], "error_event", json.dumps(c["error"], ensure_ascii=False)[:300], tr)
            msg = json.dumps(c["error"], ensure_ascii=False)
            if AUTH_RE.search(msg) and not CTX_LIMIT_RE.search(msg):
                stop_new_requests("c3_auth_error_event", {"error": msg[:200], "record_id": st["record_id"]})
            elif PUBLIC_FATAL_RE.search(msg) and not CTX_LIMIT_RE.search(msg):
                stop_new_requests("c3_public_model_route", {"error": msg[:200], "record_id": st["record_id"]})
            return "error"
        gen = c.get("generated")
        if gen:
            if flow["seen_gen"] is None:
                flow["seen_gen"] = (tr, gen[0][0])
                S["no_gen_set"].discard(st["record_id"])
            flow["last_gen"] = tr
            for typ, txt in gen:
                if typ == "content":
                    st["content_chars"] += len(txt)
                    if flow["seen_visible"] is None: flow["seen_visible"] = tr
                elif typ == "reasoning": st["reasoning_chars"] += len(txt)
                else: st["tool_calls"] += 1
            log_evt(st["record_id"], "gen:" + "+".join(sorted(set(t for t, _ in gen))),
                    (gen[0][1] if len(gen) == 1 else "")[:120], tr)
        if c.get("finish_reason"):
            flow["t_finish"] = tr; st["finish_reason"] = c["finish_reason"]
            log_evt(st["record_id"], "finish", c["finish_reason"], tr)
        if c.get("usage") is not None:
            flow["t_usage"] = tr; flow["usage_list"].append(c["usage"])
            log_evt(st["record_id"], "usage", json.dumps(c["usage"], ensure_ascii=False), tr)
        if k in ("unparseable", "non_data"):
            flow["parse_issues"] += 1                       # non-fatal (R3): counted, continue
            log_evt(st["record_id"], k, c.get("raw", "")[:160], tr)
    return None

async def send_request(rec, body, st):
    t_disp = mono(); t0w = time.time()
    dl_total = t_disp + T_TOTAL
    dl_first = t_disp + T_FIRST                # absolute from actual dispatch
    st.update({"t_dispatch_wall_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t0w)),
               "t_dispatch_ts": round(t0w, 3),
               "timeouts_s": {"connect": T_CONNECT, "first_generated": T_FIRST,
                              "read_idle": T_IDLE, "total": T_TOTAL}})
    payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
    st["req_bytes"] = len(payload)
    req = (f"POST {PATH} HTTP/1.1\r\nHost: {HOST}\r\nAuthorization: Bearer {API_KEY}\r\n"
           "Content-Type: application/json\r\nAccept: text/event-stream\r\n"
           f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n").encode() + payload
    writer = None
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(HOST, PORT), T_CONNECT)
        st["t_connect_done_ms"] = round((mono() - t_disp) * 1000, 3)
        try:
            writer.write(req)
            await asyncio.wait_for(writer.drain(), max(0.001, dl_total - mono()))
            st["t_upload_done_ms"] = round((mono() - t_disp) * 1000, 3)
        except (asyncio.TimeoutError, TimeoutError):
            st.update(status="timeout", timeout_kind="total_timeout", detail="upload_stall")
            raise _Terminal
        except (ConnectionError, OSError) as e:
            st.update(status="transport_error", error="write: " + repr(e)[:200]); raise _Terminal
        chunker = SSEChunker()
        got_byte = False; gen_seen = False
        flow = {"seen_gen": None, "seen_visible": None, "last_gen": None,
                "t_finish": None, "t_usage": None, "t_done": None,
                "usage_list": [], "resp_ids": set(), "sysfp": set(),
                "err_event": None, "parse_issues": 0}
        while True:
            now = mono()
            deadlines = [dl_total]
            if not gen_seen:
                deadlines.append(dl_first)
            if got_byte:
                deadlines.append(now + T_IDLE)
            limit = min(deadlines)
            if now >= limit:
                if now >= dl_total:
                    st.update(status="timeout", timeout_kind="total_timeout")
                elif not gen_seen and now >= dl_first:
                    st.update(status="timeout", timeout_kind="first_output_timeout")
                else:
                    st.update(status="timeout", timeout_kind="read_idle_timeout")
                break
            try:
                data = await asyncio.wait_for(reader.read(65536), limit - now)
            except (asyncio.TimeoutError, TimeoutError):
                now2 = mono()
                if now2 >= dl_total:
                    st.update(status="timeout", timeout_kind="total_timeout")
                elif not gen_seen and now2 >= dl_first:
                    st.update(status="timeout", timeout_kind="first_output_timeout")
                else:
                    st.update(status="timeout", timeout_kind="read_idle_timeout")
                break
            except (ConnectionError, OSError) as e:
                st.update(status="transport_error", error="read: " + repr(e)[:200]); break
            if not data:
                process_events(st, flow, chunker.flush(), t_disp)
                if not st.get("status"):
                    st.update(status="stream_incomplete", error="EOF before [DONE]")
                break
            if not got_byte:
                got_byte = True; st["t_first_byte_ms"] = round((mono() - t_disp) * 1000, 3)
            if "http_status" not in st:
                st["_hb"] = st.get("_hb", b"") + data
                head, sep, rest = st["_hb"].partition(b"\r\n\r\n")
                if not sep:
                    continue
                del st["_hb"]
                hl = head.decode("latin1").split("\r\n")
                try: st["http_status"] = int(hl[0].split()[1])
                except Exception: st["http_status"] = None
                hdrs = {}
                for h in hl[1:]:
                    if ":" in h: k, v = h.split(":", 1); hdrs[k.strip().lower()] = v.strip()
                st["resp_headers"] = {k: v for k, v in hdrs.items() if k in (
                    "content-type", "content-length", "transfer-encoding", "connection",
                    "x-ma-request-id", "x-modelarts-instance-group-id", "x-aigateway-traceid", "x-traceid")}
                st["x_ma_request_id"] = hdrs.get("x-ma-request-id")
                st["x_instance_group"] = hdrs.get("x-modelarts-instance-group-id")
                st["x_gateway_trace"] = hdrs.get("x-aigateway-traceid")
                if st["http_status"] is None or not (200 <= st["http_status"] < 300):
                    try:
                        capd = await read_error_body(reader, rest, hdrs, dl_total)
                    except Exception as e:
                        capd = {"status": "protocol_anomaly", "kept": rest[:ERR_BODY_CAP],
                                "declared_len": None, "framing": "error", "read_bytes": len(rest)}
                        capd["exc"] = repr(e)[:120]
                    st.update(status="http_error",
                              error_body_status=capd["status"],
                              error_body=capd["kept"].decode("utf-8", "replace"),
                              error_body_bytes_kept=len(capd["kept"]),
                              error_body_declared_len=capd["declared_len"],
                              error_body_framing=capd["framing"])
                    log_evt(st["record_id"], "http_error",
                            f"{hl[0]} | capture={capd['status']} kept={len(capd['kept'])} "
                            f"declared={capd['declared_len']} | {capd['kept'][:200].decode('utf-8','replace')!r}",
                            round((mono() - t_disp) * 1000, 3))
                    # R5 narrowed c3: status kept even if body read times out (http_status stays)
                    if st["http_status"] in (401, 403):
                        stop_new_requests("c3_auth_http_status", {"http_status": st["http_status"], "record_id": st["record_id"]})
                    else:
                        eb = st.get("error_body", "")
                        if AUTH_RE.search(eb) and not CTX_LIMIT_RE.search(eb):
                            stop_new_requests("c3_auth_error_body", {"http_status": st["http_status"], "body": eb[:200], "record_id": st["record_id"]})
                        elif PUBLIC_FATAL_RE.search(eb) and not CTX_LIMIT_RE.search(eb):
                            stop_new_requests("c3_public_model_route", {"http_status": st["http_status"], "body": eb[:200], "record_id": st["record_id"]})
                    break
                data = rest
                if not data: continue
            r = process_events(st, flow, chunker.feed(data), t_disp)
            if flow["seen_gen"] is not None: gen_seen = True
            if r: break
        if flow["seen_gen"] is not None:
            st["t_first_gen_ms"], st["t_first_gen_type"] = flow["seen_gen"]
        if flow["seen_visible"] is not None: st["t_first_visible_ms"] = flow["seen_visible"]
        if flow["last_gen"] is not None: st["t_last_gen_ms"] = flow["last_gen"]
        if flow["t_finish"] is not None: st["t_finish_ms"] = flow["t_finish"]
        if flow["t_usage"] is not None: st["t_usage_ms"] = flow["t_usage"]
        if flow["t_done"] is not None: st["t_done_ms"] = flow["t_done"]
        if flow["usage_list"]:
            st["usage_final"] = flow["usage_list"][-1]        # final event kept in full, never summed
            st["usage_events_n"] = len(flow["usage_list"])
        if flow["resp_ids"]: st["resp_id"] = sorted(flow["resp_ids"])[0]
        if flow["sysfp"]: st["system_fingerprint"] = sorted(flow["sysfp"])[0]
        st["parse_issues"] = flow["parse_issues"]
        if st.get("status") == "completed" and flow["seen_gen"] is None:
            st["empty_output"] = True
        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
    except _Terminal:
        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
    except (asyncio.TimeoutError, TimeoutError):
        st.update(status="transport_error", timeout_kind="connect_timeout", error="connect timeout")
        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
    except asyncio.CancelledError:
        st.update(status="cancelled", backend_completion="unknown")
        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
    except (ConnectionError, OSError) as e:
        st.update(status="transport_error", error="connect: " + repr(e)[:200])
        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
    except Exception as e:
        st.update(status="transport_error", error="client: " + repr(e)[:200])
        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
        log_evt(st.get("record_id"), "client_error", repr(e)[:200])
    finally:
        if writer:
            try: writer.close()
            except Exception: pass
        st.pop("_hb", None)
    return st

class _Terminal(Exception):
    """internal: jump to common close-out after early terminal state"""

async def run_one(i, rec):
    t_disp0 = mono()
    planned = T0 + rec["offset_s"]
    dev = t_disp0 - planned
    S["max_dev_ms"] = max(S["max_dev_ms"], abs(dev) * 1000)
    late_s = max(0.0, t_disp0 - planned - 0.05)
    if late_s > OBS_LATE_S:
        S["late_over_5s"] += 1
        S["max_late_s"] = max(S["max_late_s"], late_s)
    st = {"run_id": S["run_id"], "record_id": rec["record_id"], "hash_id": rec.get("hash_id"),
          "appid": rec["appid"], "ab": "A" if rec["appid"] == "com.huawei.ucd.uiplus.wa" else "B",
          "source_phase": rec.get("phase"), "phase": "measurement",
          "idx": i, "planned_offset_s": rec["offset_s"],
          "dispatch_dev_ms": round(dev * 1000, 3), "dispatch_late_s": round(late_s, 3),
          "inflight_at_dispatch": S["inflight"], "no_gen_inflight_at_dispatch": len(S["no_gen_set"]),
          "spec_alias": rec.get("spec_alias"),
          "source_file": rec.get("source_file"), "csv_line": rec.get("csv_logical_line"),
          "events": 0, "content_chars": 0, "reasoning_chars": 0, "tool_calls": 0,
          "conn_mode": "one connection per request, no reuse, no retry"}
    try:
        REQ_FD.seek(rec["req_offset"])
        raw_line = REQ_FD.read(rec["req_len"])
        src_body = json.loads(raw_line)["request_body"]
        st["src_sha256"] = hashlib.sha256(raw_line).hexdigest()
        st["orig_model"] = src_body.get("model")
        ok, body, capinfo = adapt_body(src_body)
        st["cap_adaptation"] = capinfo
        if not ok:
            st.update(status="pre_send_param_anomaly", sent=False)
            log_evt(rec["record_id"], "pre_send_param_anomaly", capinfo["anomaly"])
            return
        st["sent"] = True
        S["sent"] += 1                    # HTTP call initiated (anomaly rows never get here)
        payload_probe = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        st["sent_sha256"] = hashlib.sha256(payload_probe).hexdigest()
        S["no_gen_set"].add(rec["record_id"])
        await send_request(rec, body, st)
    except asyncio.CancelledError:
        st.update(status="cancelled", backend_completion="unknown")
    except Exception as e:
        st.update(status="transport_error", error="client: " + repr(e)[:200])
        log_evt(rec["record_id"], "client_error", repr(e)[:200])
    finally:
        REG.discard(asyncio.current_task())
        record_terminal(st)

# ---------------------------------------------------------------- scheduler / housekeeping
async def scheduler(plan):
    global T0
    T0 = mono()
    json.dump({"run_id": S["run_id"], "t0_wall_utc": wall(), "t0_mono": T0, "url": URL,
               "endpoint": f"{HOST}:{PORT}", "plan_n": len(plan),
               "timeouts_s": {"connect": T_CONNECT, "first_generated": T_FIRST,
                              "read_idle": T_IDLE, "total": T_TOTAL},
               "send_window_s": T_SEND_WINDOW, "global_end_s": GLOBAL_END_S,
               "rules": "P3-5: no warmup, all-measurement, cap=min(orig,1024), "
                        "ordinary failures continue, c1/c2/c4 observation-only, "
                        "c3 fatal = auth/public-model-route/write-failure only",
               "sent_definition": "task dispatched (call initiated); per-row "
                                  "t_connect_done_ms/t_upload_done_ms are the upload evidence",
               "client": "python3 asyncio raw-socket v3, single thread, one conn per request"},
              open(os.path.join(P3_DIR, "run_start.json"), "w"), indent=2, ensure_ascii=False)
    log_evt(None, "t0", wall())
    while S["next"] < len(plan):
        if S["stop_new"]: break
        now = mono(); rec = plan[S["next"]]; due = T0 + rec["offset_s"]
        if due - T0 >= T_SEND_WINDOW:                        # beyond send window: never dispatch
            log_evt(None, "send_end_reached_with_plan_left",
                    json.dumps({"next": S["next"], "plan_left": len(plan) - S["next"]})[:200])
            break
        if now < due:
            await asyncio.sleep(min(due - now, 0.25)); continue
        # R4: inflight cap / lateness are observations, never stops
        if S["inflight"] >= OBS_INFLIGHT and not S["obs_inflight_warned"]:
            S["obs_inflight_warned"] = True
            log_evt(None, "obs_inflight_ge64", json.dumps({"inflight": S["inflight"], "next": S["next"]})[:200])
        S["next"] += 1; S["dispatched"] += 1; S["inflight"] += 1
        S["max_inflight"] = max(S["max_inflight"], S["inflight"])
        if S["inflight"] < OBS_INFLIGHT: S["obs_inflight_warned"] = False
        t = asyncio.create_task(run_one(S["next"] - 1, rec)); REG.add(t)
        await asyncio.sleep(0)
    log_evt(None, "scheduler_exit", json.dumps({"sent": S["sent"], "next": S["next"],
                                                "stop": S["stop_reason"]})[:200])

def write_ledger(plan):
    got = {}
    try:
        for l in open(os.path.join(P3_DIR, "results.jsonl")):
            r = json.loads(l); got[r["record_id"]] = r
    except FileNotFoundError:
        pass
    with open(os.path.join(P3_DIR, "plan_ledger.jsonl"), "w") as f:
        for rec in plan:
            r = got.get(rec["record_id"])
            f.write(json.dumps({
                "record_id": rec["record_id"], "appid": rec["appid"],
                "source_phase": rec.get("phase"), "phase": "measurement",
                "planned_offset_s": rec["offset_s"],
                "sent": bool(r and r.get("sent")),
                "terminal_status": (r or {}).get("status"),
                "not_sent_reason": (None if (r and r.get("sent")) else
                                    ((r or {}).get("status") == "pre_send_param_anomaly" and "pre_send_param_anomaly") or
                                    (S["stop_reason"] or "send_window_ended_or_not_reached")),
            }, ensure_ascii=False) + "\n")
async def housekeeping(plan):
    stop_path = os.path.join(P3_DIR, "STOP")
    while True:
        await asyncio.sleep(2 if TEST else 10)
        try:
            def _disk():
                stv = os.statvfs(P3_DIR); return stv.f_bavail * stv.f_frsize
            def _rss():
                for l in open("/proc/self/status"):
                    if l.startswith("VmRSS:"): return int(l.split()[1]) * 1024
            if not S["stop_new"] and os.path.exists(stop_path):
                stop_new_requests("c6_user_stop", {"via": "STOP sentinel file"})
            # R5: disk below min = collection integrity risk -> stop; RSS = observation only
            if not S["stop_new"] and _disk() < DISK_MIN_BYTES:
                stop_new_requests("c5_disk_lt_1gib", {"free_bytes": _disk()})
            if (S["stop_new"] or S["next"] >= len(plan)) and S["drain_deadline"] is None:
                S["drain_deadline"] = min((mono() - T0) + DRAIN_MAX, GLOBAL_END_S)
            dd = S["drain_deadline"] if S["drain_deadline"] is not None else GLOBAL_END_S
            if S["inflight"] > 0 and mono() - T0 >= dd:
                for t in list(REG): t.cancel()
                await asyncio.sleep(0.2)
            rss = _rss()
            prog = {"t_rel_s": round(mono() - T0, 1), "wall_utc": wall(),
                    "dispatched": S["dispatched"], "sent_calls_initiated": S["sent"],
                    "next_plan_idx": S["next"], "plan_total": len(plan),
                    "terminals": S["term_seq"], "completed_ok": S["term_ok"], "failed": S["term_fail"],
                    "cancelled": S["cancelled"], "pre_send_anomaly": S["pre_send_anomaly"],
                    "inflight": S["inflight"], "inflight_no_first_gen": len(S["no_gen_set"]),
                    "max_inflight": S["max_inflight"],
                    "max_dispatch_dev_ms": round(S["max_dev_ms"], 3),
                    "late_over_5s": S["late_over_5s"], "max_late_s": round(S["max_late_s"], 2),
                    "usage_pair_ok": S["usage_pair_ok"], "usage_pair_bad": S["usage_pair_bad"],
                    "fail_streak": S["fail_streak"], "last20_fails": S["last20"].count(False),
                    "c2_would_trigger_count": S["c2_would_trigger_count"],
                    "c2_would_trigger_first": S["c2_would_trigger_first"],
                    "stop": ({"reason": S["stop_reason"], "t_rel_s": S["stop_t"]} if S["stop_new"] else None),
                    "drain_deadline_rel_s": round(dd, 1),
                    "disk_free_bytes": _disk(), "rss_bytes": rss,
                    "rss_over_budget": rss > S.get("mem_budget", 4 << 30)}
            tmp = os.path.join(P3_DIR, "progress.json.tmp")
            with open(tmp, "w") as f: json.dump(prog, f)
            os.replace(tmp, os.path.join(P3_DIR, "progress.json"))
            try:
                F_INF.write(json.dumps(prog) + "\n"); F_INF.flush()
            except Exception as e:
                log_evt(None, "bug_inflight_write", repr(e)[:120])   # non-core: bug, continue
            if ((S["stop_new"] or S["next"] >= len(plan)) and S["inflight"] == 0) \
                    or mono() - T0 >= GLOBAL_END_S + 5:
                break
        except Exception as e:
            # progress/summary faults are non-core (§5): log and continue; core files
            # are written via write_result/log_evt which stop the run on failure
            try: log_evt(None, "bug_housekeeping", repr(e)[:160])
            except Exception: pass
            if not S["stop_new"] and mono() - T0 >= GLOBAL_END_S + 60:
                break
    fin = {k: (sorted(v) if k == "no_gen_set" else v) for k, v in S.items() if k not in ("last20",)}
    fin["t_end_rel_s"] = round(mono() - T0, 1); fin["t_end_wall_utc"] = wall()
    json.dump(fin, open(os.path.join(P3_DIR, "run_final_state.json"), "w"), indent=2, ensure_ascii=False)
    write_ledger(plan)
    F_RES.flush(); F_EVT.flush(); F_INF.flush()

async def main():
    global F_RES, F_EVT, F_INF, REQ_FD
    plan = [json.loads(l) for l in open(os.path.join(P3_DIR, "selected_requests.jsonl"))]
    run_id = os.environ.get("P3_RUN_ID", "p3-5-" + time.strftime("%Y%m%dT%H%M%S", time.gmtime()))
    new_state(run_id, len(plan))
    _mem0 = int(open("/proc/meminfo").read().split("MemAvailable:")[1].split("kB")[0]) * 1024
    try: _cg = int(open("/sys/fs/cgroup/memory.max").read())
    except Exception: _cg = 2 ** 62
    S["mem_budget"] = min(4 << 30, 0.25 * min(_mem0, _cg))
    F_RES = open(os.path.join(P3_DIR, "results.jsonl"), "a", buffering=1)
    F_EVT = open(os.path.join(P3_DIR, "events.jsonl"), "a", buffering=1024 * 1024)
    F_INF = open(os.path.join(P3_DIR, "inflight.jsonl"), "a", buffering=1)
    REQ_FD = open(os.path.join(P3_DIR, "data", "requests.jsonl"), "rb")
    for sig in (signal.SIGTERM, signal.SIGINT):
        try: asyncio.get_running_loop().add_signal_handler(
            sig, lambda: stop_new_requests("c6_user_stop", {"via": "signal"}))
        except Exception: pass
    h = asyncio.create_task(housekeeping(plan))
    await scheduler(plan)
    if REG:
        await asyncio.gather(*list(REG), return_exceptions=True)
    if not h.done():
        await asyncio.gather(h, return_exceptions=True)

if __name__ == "__main__":
    if not P3_DIR: sys.exit("P3_DIR required")
    asyncio.run(main())

```

### 附录 B 验收 harness 源码（acceptance_v3.py，全文）

```python
#!/usr/bin/env python3
"""P3-5 §5 offline acceptance for replay_client_v3 — loopback only, no real
endpoint, no auth, no request to the production gateway at any point.

Nine groups (spec §5):
 G1 c2 counting/window: every terminal (success included) enters the window,
    evaluation on every terminal, would-trigger recorded, NEVER stops.
 G2 ordinary failures -> following requests still sent independently.
 G3 semantic grading: 401 -> stop; SSE "model not exist" -> stop; plain
    InvalidParameter and context-limit-with-model-wording -> continue.
 G4 error capture: framing variants + HTTP status preserved when the error
    body read itself times out.
 G5 deadlines: heartbeat/headers do not cancel first-gen; DONE-then-hang ends
    at DONE; empty protocol completion does not wait for T_FIRST.
 G6 metering: final usage = last event not sum; C=0 is a valid pair; missing
    usage -> observation, no stop.
 G7 write failure: results.jsonl write error stops new sends; non-core
    (inflight.jsonl) write bug continues.
 G8 cap/parameter adaptation incl. both-present, null, invalid -> anomaly.
 G9 scheduling: inflight>64 continues, late>5s continues, t0 not reset,
    one terminal per row, not-sent ledger reasons, old-warmup-window requests
    counted as measurement, drain-deadline cancel -> cancelled.
"""
import asyncio, json, os, re, socket, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(HERE, "acc_v3_cases")
os.makedirs(CASES, exist_ok=True)
os.environ["P3_TEST_MODE"] = "1"
os.environ["P3_URL"] = "[http://127.0.0.1](http://127.0.0.1):1/none"      # loopback guard BEFORE import
sys.path.insert(0, HERE)
import replay_client_v3 as rc

RESULTS = []
def check(case, cond, msg):
    RESULTS.append((case, bool(cond), msg))
    print(("  ok " if cond else "  FAIL ") + msg, flush=True)

# ---------------------------------------------------------------- SSE/response builders
ROLE = json.dumps({"choices": [{"delta": {"role": "assistant"}}]})
GEN = json.dumps({"choices": [{"delta": {"content": "Hello world"}}], "id": "resp-acc"})
FIN = json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]})
def USAGE(p=100, c=50, o=7):
    return json.dumps({"choices": [], "usage": {"prompt_tokens": p, "completion_tokens": o,
                                                "prompt_tokens_details": {"cached_tokens": c}}})
DONE_EV = "[DONE]"

def sse_chunk(payload):
    ch = ("data: " + payload + "\n\n").encode()
    return ("%x\r\n" % len(ch)).encode() + ch + b"\r\n"

def http_head(status, extra=()):
    txt = f"HTTP/1.1 {status} {('OK' if status == 200 else 'Err')}\r\n"
    for k, v in extra: txt += f"{k}: {v}\r\n"
    return txt.encode() + b"\r\n"            # empty line terminates the header block

def chunked_sse(events, hold_open_after_s=0.0, heartbeat_before=None):
    body = b""
    if heartbeat_before:
        for hb in heartbeat_before: body += sse_chunk(":" + hb)
    for e in events: body += sse_chunk(e)
    return http_head(200, [("Content-Type", "text/event-stream"),
                           ("Transfer-Encoding", "chunked")]) + body + b"0\r\n\r\n"

def cl_body(status, payload: bytes):
    return http_head(status, [("Content-Type", "application/json"),
                              ("Content-Length", str(len(payload)))]) + payload

async def drain_request(r, timeout_s=5.0, cap=64 * 1024 * 1024):
    """Fully read the client request (headers + Content-Length body). Without
    this the kernel turns a close-with-unread-data into RST and every case
    degenerates into ConnectionResetError."""
    try:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = await asyncio.wait_for(r.read(65536), timeout_s)
            if not chunk: return
            data += chunk
        head, _, rest = data.partition(b"\r\n\r\n")
        m = re.search(rb"Content-Length: (\d+)", head, re.I)
        need = int(m.group(1)) if m else 0
        got = len(rest)
        while got < need:
            chunk = await asyncio.wait_for(r.read(min(need - got, 1 << 20)), timeout_s)
            if not chunk: return
            got += len(chunk)
    except Exception:
        pass

async def handle_conn(r, w, outcome):
    try:
        letter = outcome
        arg = None
        if ":" in outcome: letter, arg = outcome.split(":", 1)
        if letter not in ("s", "us"):        # black-hole letters deliberately never read
            await drain_request(r)
        if letter == "slow":
            await asyncio.sleep(float(arg)); letter = "o"
        if letter == "o":
            w.write(chunked_sse([ROLE, GEN, FIN, USAGE(), DONE_EV]))
        elif letter == "u2":    # two usage events -> last must win, never summed
            w.write(chunked_sse([ROLE, GEN, USAGE(100, 50), USAGE(200, 80), FIN, DONE_EV]))
        elif letter == "uc":    # cached_tokens = 0 -> valid pair
            w.write(chunked_sse([ROLE, GEN, FIN, USAGE(100, 0), DONE_EV]))
        elif letter == "un":    # no usage event at all
            w.write(chunked_sse([ROLE, GEN, FIN, DONE_EV]))
        elif letter == "eo":    # role only, no generated content, then DONE
            w.write(chunked_sse([ROLE, DONE_EV]))
        elif letter == "dh":    # DONE then server keeps socket open (hang)
            w.write(chunked_sse([ROLE, GEN, FIN, USAGE(), DONE_EV]))
            await w.drain(); await asyncio.sleep(3.0)
        elif letter == "e":     # EOF before DONE
            w.write(chunked_sse([ROLE, GEN, FIN, USAGE()]))
        elif letter == "h":     # heartbeats, no generation, then silence
            w.write(http_head(200, [("Content-Type", "text/event-stream"),
                                    ("Transfer-Encoding", "chunked")]))
            for _ in range(8):
                w.write(sse_chunk(": keepalive"))
                await w.drain(); await asyncio.sleep(0.4)
            await asyncio.sleep(5.0)
        elif letter == "H":     # headers then silence
            w.write(http_head(200, [("Content-Type", "text/event-stream"),
                                    ("Transfer-Encoding", "chunked")]))
            await w.drain(); await asyncio.sleep(5.0)
        elif letter == "m":     # gen then idle silence
            w.write(chunked_sse([ROLE, GEN]))
            await w.drain(); await asyncio.sleep(5.0)
        elif letter == "s":     # accept, never read, never respond
            await asyncio.sleep(5.0)
        elif letter == "us":    # read headers only, never read body, never respond
            await asyncio.sleep(10.0)
        elif letter == "w":     # content drips past total deadline
            w.write(http_head(200, [("Content-Type", "text/event-stream"),
                                    ("Transfer-Encoding", "chunked")]))
            for _ in range(30):
                w.write(sse_chunk(GEN))
                await w.drain(); await asyncio.sleep(0.5)
        elif letter == "gg":    # 200 chunked non-SSE garbage, no DONE, EOF
            gar = b"NOT SSE GARBAGE {{{\n\n" * 3
            w.write(http_head(200, [("Content-Type", "text/plain"),
                                    ("Transfer-Encoding", "chunked")]))
            w.write(("%x\r\n" % len(gar)).encode() + gar + b"\r\n" + b"0\r\n\r\n")
        elif letter == "mn":    # SSE in-stream public model-not-exist error
            w.write(http_head(200, [("Content-Type", "text/event-stream"),
                                    ("Transfer-Encoding", "chunked")]))
            w.write(sse_chunk(json.dumps({"error": {"message": "Model not exist: no-such-model",
                                                    "code": "ModelNotExist"}})))
            await w.drain(); await asyncio.sleep(2.0)
        elif letter == "x4":    # plain InvalidParameter 400
            w.write(cl_body(400, json.dumps({"error": {"message":
                       "InvalidParameter: max_tokens must be positive",
                       "code": "InvalidParameter"}}).encode()))
        elif letter == "xl":    # context-limit 400 whose text mentions 'model'
            w.write(cl_body(400, json.dumps({"error": {"message":
                       "This model's maximum context length is 4096 tokens. However, you requested "
                       "100000 tokens. Please reduce the length of the messages.",
                       "code": "InvalidParameter"}}).encode()))
        elif letter == "r4":
            w.write(cl_body(429, json.dumps({"error": {"message": "Too many requests"}}).encode()))
        elif letter == "g5":
            w.write(cl_body(int(arg), json.dumps({"error": {"message": "upstream error"}}).encode()))
        elif letter == "a4":
            w.write(cl_body(401, json.dumps({"error": {"message": "Unauthorized: invalid API key"}}).encode()))
        elif letter == "f":
            w.write(cl_body(500, json.dumps({"error": {"message": "boom"}}).encode()))
        elif letter == "F":     # 400, headers and body in separate writes
            pay = json.dumps({"error": {"message": "InvalidParameter split"}}).encode()
            w.write(http_head(400, [("Content-Type", "application/json"),
                                    ("Content-Length", str(len(pay)))]))
            await w.drain(); await asyncio.sleep(0.2); w.write(pay)
        elif letter == "c":     # 500 chunked error body
            pay = json.dumps({"error": {"message": "chunked failure"}}).encode()
            w.write(http_head(500, [("Transfer-Encoding", "chunked")]))
            w.write(("%x\r\n" % len(pay)).encode() + pay + b"\r\n" + b"0\r\n\r\n")
        elif letter == "z":
            w.write(http_head(400, [("Content-Length", "0")]))
        elif letter == "b":     # error body larger than 64KiB capture cap
            pay = b"{\"error\":{\"message\":\"" + b"x" * 200000 + b"\"}}"
            w.write(cl_body(400, pay))
        elif letter == "p":     # declared CL body, partial then stall
            w.write(http_head(400, [("Content-Length", "100000")]))
            await w.drain(); await asyncio.sleep(0.2)
            w.write(b"{\"partial\":")
            await w.drain(); await asyncio.sleep(5.0)
        elif letter == "d":     # close-delimited error body
            w.write(http_head(400, [("Content-Type", "application/json")]))
            await w.drain(); await asyncio.sleep(0.1)
            w.write(json.dumps({"error": {"message": "close delimited"}}).encode())
        elif letter == "r":     # TCP RST via SO_LINGER(1,0) + raw fd close
            sock = w.get_extra_info("socket")
            import struct as _st
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, _st.pack("ii", 1, 0))
            fd = sock.detach()
            os.close(fd)
            return
        await w.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        try: w.close()
        except Exception: pass

class CaseServer:
    def __init__(self, outcomes, default="o"):
        self.outcomes = list(outcomes); self.default = default
        self.i = 0; self.conns = 0
        self.live_conns = 0; self.max_live = 0
    async def serve(self):
        self.srv = await asyncio.start_server(self._h, "127.0.0.1", 0)
        return self.srv.sockets[0].getsockname()[1]
    async def _h(self, r, w):
        outcome = self.outcomes[self.i] if self.i < len(self.outcomes) else self.default
        self.i += 1; self.conns += 1
        self.live_conns += 1; self.max_live = max(self.max_live, self.live_conns)
        try:
            await handle_conn(r, w, outcome)
        finally:
            self.live_conns -= 1
    def close(self):
        try: self.srv.close()
        except Exception: pass

# ---------------------------------------------------------------- case driver
def build_case_dir(name, n, bodies=None):
    d = os.path.join(CASES, name); os.makedirs(d, exist_ok=True)
    rp = os.path.join(d, "requests.jsonl")
    offs = []
    with open(rp, "wb") as f:
        for i in range(n):
            rb = {"model": "orig-model",
                  "messages": [{"role": "user", "content": "ping %d" % i}]}
            if bodies and i < len(bodies) and bodies[i] is not None: rb.update(bodies[i])
            b = json.dumps({"record_id": f"{name}-{i:03d}", "request_body": rb}).encode()
            offs.append((f.tell(), len(b) + 1)); f.write(b + b"\n")
    return d, rp, offs

def make_plan(name, offsets, offs, appids=None, phases=None):
    return [{"record_id": f"{name}-{i:03d}", "appid": (appids[i] if appids else "com.huawei.cloud.ioc.global"),
             "offset_s": o, "req_offset": offs[i][0], "req_len": offs[i][1],
             "phase": (phases[i] if phases else "old_phase_label"),
             "hash_id": None, "spec_alias": None, "source_file": None, "csv_logical_line": None}
            for i, o in enumerate(offsets)]

async def run_sched_case(name, outcomes, offsets, patches=None, bodies=None,
                         appids=None, phases=None, with_hk=False, default="o"):
    d, rp, offs = build_case_dir(name, len(offsets), bodies)
    plan = make_plan(name, offsets, offs, appids, phases)
    srv = CaseServer(outcomes, default)
    port = await srv.serve()
    saved = {k: getattr(rc, k) for k in (patches or {})}
    for k, v in (patches or {}).items(): setattr(rc, k, v)
    rc.P3_DIR = d
    rc.F_RES = open(os.path.join(d, "results.jsonl"), "a", buffering=1)
    rc.F_EVT = open(os.path.join(d, "events.jsonl"), "a", buffering=1)
    rc.F_INF = open(os.path.join(d, "inflight.jsonl"), "a", buffering=1)
    rc.REQ_FD = open(rp, "rb")
    rc.new_state("acc-" + name, len(plan))
    rc.S["mem_budget"] = 1 << 40
    rc.HOST, rc.PORT = "127.0.0.1", port
    try:
        hk = asyncio.create_task(rc.housekeeping(plan)) if with_hk else None
        await rc.scheduler(plan)
        if rc.REG: await asyncio.gather(*list(rc.REG), return_exceptions=True)
        if hk is not None:
            await asyncio.wait_for(hk, 30)
        state = {k: v for k, v in rc.S.items() if k not in ("no_gen_set",)}
        rows = [json.loads(l) for l in open(os.path.join(d, "results.jsonl"))]
        evs = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
        return rows, state, evs, d, plan, srv
    finally:
        for k, v in saved.items(): setattr(rc, k, v)
        srv.close()
        for f in (rc.F_RES, rc.F_EVT, rc.F_INF, rc.REQ_FD):
            try: f.close()
            except Exception: pass

async def run_single(name, outcome, patches=None, body=None):
    """one request against a fresh case server; returns (row, state, dir, srv)"""
    d, rp, offs = build_case_dir(name, 1, [body])
    plan = make_plan(name, [0.0], offs)
    srv = CaseServer([outcome])
    port = await srv.serve()
    saved = {k: getattr(rc, k) for k in (patches or {})}
    for k, v in (patches or {}).items(): setattr(rc, k, v)
    rc.P3_DIR = d
    rc.F_RES = open(os.path.join(d, "results.jsonl"), "a", buffering=1)
    rc.F_EVT = open(os.path.join(d, "events.jsonl"), "a", buffering=1)
    rc.F_INF = open(os.path.join(d, "inflight.jsonl"), "a", buffering=1)
    rc.REQ_FD = open(rp, "rb")
    rc.new_state("acc-" + name, 1)
    rc.S["mem_budget"] = 1 << 40
    rc.T0 = rc.mono()
    rc.HOST, rc.PORT = "127.0.0.1", port
    try:
        await rc.run_one(0, plan[0])
        state = {k: v for k, v in rc.S.items() if k not in ("no_gen_set",)}
        row = json.loads(open(os.path.join(d, "results.jsonl")).read())
        evs = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
        return row, state, evs, d, srv
    finally:
        for k, v in saved.items(): setattr(rc, k, v)
        srv.close()
        for f in (rc.F_RES, rc.F_EVT, rc.F_INF, rc.REQ_FD):
            try: f.close()
            except Exception: pass

# ================================================================ groups
async def g1_c2():
    print("\n== G1 c2 counting/window (observation only) ==")
    P = {"T_SEND_WINDOW": 30.0, "GLOBAL_END_S": 40.0}
    seq = "ffff" + "o" * 14 + "f" + "o"          # 20 terminals, 5th fail at #19, #20 success
    rows, S, evs, d, plan, srv = await run_sched_case(
        "c2_win_success_terminal", list(seq), [i * 0.5 for i in range(20)], patches=P)
    check("c2_win_success_terminal", len(rows) == 20, "all 20 terminals recorded")
    check("c2_win_success_terminal", S["stop_new"] is False and S["stop_reason"] is None,
          "run NOT stopped by window would-trigger")
    wt = S["c2_would_trigger_first"]
    check("c2_win_success_terminal", wt is not None and wt["terminal_seq"] == 20,
          f"would-trigger recorded at terminal #{(wt or {}).get('terminal_seq')} (20th terminal is a SUCCESS with 5 fails in window)")
    check("c2_win_success_terminal", wt and wt["last20_len"] == 20 and wt["last20_fails"] == 5,
          "window snapshot: 20 terminals, 5 fails")
    check("c2_win_success_terminal", rows[-1]["status"] == "completed",
          "terminal #20 itself is the success row")

    seq = "fffff" + "ooo"
    rows, S, evs, d, plan, srv = await run_sched_case(
        "c2_streak_no_stop", list(seq), [i * 0.5 for i in range(8)], patches=P)
    check("c2_streak_no_stop", S["stop_new"] is False, "5 consecutive failures did not stop run")
    check("c2_streak_no_stop", S["c2_would_trigger_first"] is not None
          and S["c2_would_trigger_first"]["terminal_seq"] == 5, "streak would-trigger at terminal 5")
    check("c2_streak_no_stop", len(rows) == 8 and sum(1 for r in rows if r["status"] == "completed") == 3,
          "requests after the streak still sent and completed")

    seq = "ffff" + "o" * 16 + "f"               # 21 terminals; at #21 window holds only 4 fails
    rows, S, evs, d, plan, srv = await run_sched_case(
        "c2_slide_out", list(seq), [i * 0.5 for i in range(21)], patches=P)
    check("c2_slide_out", S["c2_would_trigger_first"] is None,
          "old failures sliding out of the 20-window -> no trigger")

    rows, S, evs, d, plan, srv = await run_sched_case(
        "c2_all_fail_no_stop", ["f"] * 10 + ["o"], [i * 0.5 for i in range(11)], patches=P)
    check("c2_all_fail_no_stop", S["stop_new"] is False and len(rows) == 11,
          "10 straight failures: run continued, all 11 dispatched")

async def g2_continue():
    print("\n== G2 ordinary failure -> next request independent ==")
    cases = [("cont_ctx400_modelword", "xl"), ("cont_plain400", "x4"), ("cont_429", "r4"),
             ("cont_500", "g5:500"), ("cont_502", "g5:502"), ("cont_504", "g5:504"),
             ("cont_firstgen_timeout", "H"), ("cont_idle_timeout", "m"),
             ("cont_total_timeout", "w"), ("cont_garbage", "gg"), ("cont_eof_no_done", "e")]
    for name, bad in cases:
        rows, S, evs, d, plan, srv = await run_sched_case(name, [bad, "o"], [0.0, 0.8])
        byid = {r["record_id"]: r for r in rows}      # rows are in TERMINAL order
        r0, r1 = byid[f"{name}-000"], byid[f"{name}-001"]
        check(name, S["stop_reason"] is None, "no stop")
        check(name, len(rows) == 2 and r1["status"] == "completed"
              and r1["t_first_gen_ms"] is not None and r1.get("usage_final") is not None,
              "second request sent independently and completed after first failed")
        if name == "cont_ctx400_modelword":
            check(name, r0["status"] == "http_error" and r0["http_status"] == 400
                  and "model" in r0.get("error_body", "") and "context" in r0.get("error_body", ""),
                  "first row: 400 captured with model-worded context-limit text")
        if name == "cont_garbage":
            check(name, r0["status"] == "stream_incomplete" and r0["parse_issues"] >= 3,
                  "garbage counted as parse issues, stream incomplete, no stop")
        if name in ("cont_firstgen_timeout", "cont_idle_timeout", "cont_total_timeout"):
            check(name, r0["status"] == "timeout" and r0["timeout_kind"] in
                  ("first_output_timeout", "read_idle_timeout", "total_timeout"),
                  f"first row timeout_kind={r0.get('timeout_kind')}")
    # connection refused at transport level, then a healthy request
    _probe = socket.socket(); _probe.bind(("127.0.0.1", 0)); closed_p = _probe.getsockname()[1]
    _probe.close()                                   # now (almost surely) nothing listens here
    d2, rp2, offs2 = build_case_dir("cont_conn_refused", 2)
    plan2 = make_plan("cont_conn_refused", [0.0, 0.3], offs2)
    s2 = CaseServer(["o"]); p2 = await s2.serve()
    rc.P3_DIR = d2
    rc.F_RES = open(os.path.join(d2, "results.jsonl"), "a", buffering=1)
    rc.F_EVT = open(os.path.join(d2, "events.jsonl"), "a", buffering=1)
    rc.F_INF = open(os.path.join(d2, "inflight.jsonl"), "a", buffering=1)
    rc.REQ_FD = open(rp2, "rb")
    rc.new_state("acc-cont_conn_refused", 2); rc.S["mem_budget"] = 1 << 40
    rc.T0 = rc.mono()
    rc.HOST, rc.PORT = "127.0.0.1", closed_p
    await rc.run_one(0, plan2[0])
    rc.HOST, rc.PORT = "127.0.0.1", p2
    await rc.run_one(1, plan2[1])
    byid = {r["record_id"]: r for r in (json.loads(l) for l in open(os.path.join(d2, "results.jsonl")))}
    s2.close()
    check("cont_conn_refused", byid["cont_conn_refused-000"]["status"] == "transport_error",
          "refused -> transport_error")
    check("cont_conn_refused", byid["cont_conn_refused-001"]["status"] == "completed",
          "next request to healthy server completed")

async def g3_semantics():
    print("\n== G3 semantic stop grading ==")
    rows, S, evs, d, plan, srv = await run_sched_case("stop_401", ["a4", "o"], [0.0, 0.8])
    check("stop_401", S["stop_reason"] == "c3_auth_http_status", f"stop_reason={S['stop_reason']}")
    check("stop_401", len(rows) == 1 and rows[0]["http_status"] == 401,
          "only the 401 request recorded; follow-on NOT dispatched")
    rc.P3_DIR = d; rc.write_ledger(plan)
    led = [json.loads(l) for l in open(os.path.join(d, "plan_ledger.jsonl"))]
    check("stop_401", led[1]["sent"] is False and led[1]["not_sent_reason"] == "c3_auth_http_status",
          "ledger marks unsent request with stop reason")

    rows, S, evs, d, plan, srv = await run_sched_case("stop_model_not_exist", ["mn", "o"], [0.0, 0.8])
    check("stop_model_not_exist", S["stop_reason"] == "c3_public_model_route",
          f"SSE 'Model not exist' stops; reason={S['stop_reason']}")
    check("stop_model_not_exist", rows[0]["status"] == "api_error" and len(rows) == 1,
          "in-stream error event terminal, follow-on not dispatched")

async def g4_capture():
    print("\n== G4 error-body capture ==")
    for name, oc, want_status, want_body in [
            ("cap_500_cl", "f", "complete", "boom"),
            ("cap_400_split", "F", "complete", "InvalidParameter split"),
            ("cap_500_chunked", "c", "complete", "chunked failure"),
            ("cap_cl0", "z", "declared_empty", ""),
            ("cap_200kb_trunc", "b", "truncated_over_cap", None),
            ("cap_close_delim", "d", "complete", "close delimited"),
            ("cap_rst", "r", None, None),
            ("cap_partial_stall", "p", "read_timeout_partial", None)]:
        row, S, evs, d, srv = await run_single(name, oc)
        if oc == "r":
            check(name, row["status"] == "transport_error", "RST -> transport_error (no phantom body)")
        elif oc == "p":
            check(name, row.get("status") == "http_error" and row.get("http_status") == 400,
                  "HTTP status preserved when error-body read times out")
            check(name, row.get("error_body_status") == "read_timeout_partial",
                  f"body capture state={row.get('error_body_status')}")
        else:
            check(name, row["status"] == "http_error" and row["error_body_status"] == want_status,
                  f"{oc}: capture={row.get('error_body_status')}")
            if want_body is not None:
                check(name, want_body in row.get("error_body", ""), "error body text captured")
            if oc == "b":
                check(name, row.get("error_body_bytes_kept") == rc.ERR_BODY_CAP
                      and (row.get("error_body_declared_len") or 0) > rc.ERR_BODY_CAP,
                      "over-cap body truncated at 64KiB with declared length recorded")

async def g5_deadlines():
    print("\n== G5 deadlines ==")
    row, S, evs, d, srv = await run_single("hb_no_cancel_first_gen", "h")
    check("hb_no_cancel_first_gen", row["status"] == "timeout"
          and row["timeout_kind"] == "first_output_timeout",
          "heartbeats do not cancel the absolute first-generated deadline")
    check("hb_no_cancel_first_gen", row.get("t_first_byte_ms") is not None
          and row.get("t_first_gen_ms") is None, "first byte seen (heartbeats), no generation")
    row, S, evs, d, srv = await run_single("headers_no_cancel", "H")
    check("headers_no_cancel", row["status"] == "timeout" and row["timeout_kind"] == "first_output_timeout",
          "headers alone do not cancel first-gen deadline")
    row, S, evs, d, srv = await run_single("done_then_hang", "dh")
    check("done_then_hang", row["status"] == "completed" and row.get("t_done_ms") is not None,
          "DONE ends the request")
    lag = row["t_close_ms"] - row["t_done_ms"]
    check("done_then_hang", 0 <= lag < 800, f"terminal right after DONE (lag={lag:.0f}ms), no hang wait")
    row, S, evs, d, srv = await run_single("empty_output_fast", "eo")
    check("empty_output_fast", row["status"] == "completed" and row.get("empty_output") is True,
          "protocol-complete without generation -> completed+empty_output")
    check("empty_output_fast", row["t_close_ms"] < 1500,
          f"no 180s wait for empty completion (t_close={row['t_close_ms']:.0f}ms)")

async def g6_metering():
    print("\n== G6 usage metering ==")
    row, S, evs, d, srv = await run_single("usage_last_not_sum", "u2")
    u = row.get("usage_final") or {}
    check("usage_last_not_sum", row["usage_events_n"] == 2 and u.get("prompt_tokens") == 200,
          f"two usage events -> final kept (P={u.get('prompt_tokens')}, not 300)")
    row, S, evs, d, srv = await run_single("usage_c0_valid", "uc")
    u = row.get("usage_final") or {}
    check("usage_c0_valid", row["status"] == "completed" and u.get("prompt_tokens_details", {}).get("cached_tokens") == 0,
          "C=0 completed with cached_tokens=0 preserved")
    check("usage_c0_valid", S["usage_pair_ok"] == 1, "C=0 counted as VALID pair (no zero-fill)")
    row, S, evs, d, srv = await run_single("usage_missing", "un")
    check("usage_missing", row["status"] == "completed" and row.get("usage_final") is None,
          "missing usage -> completed, no usage, no stop")
    check("usage_missing", S["usage_pair_bad"] == 1 and S["stop_reason"] is None,
          "missing usage counted as bad pair (observation)")

async def g7_write_failure():
    print("\n== G7 collection write failure ==")
    class BrokenW:
        def write(self, s): raise OSError("disk full (simulated)")
        def flush(self): pass
    d, rp, offs = build_case_dir("wf_results_stop", 3)
    plan = make_plan("wf_results_stop", [0.0, 0.5, 1.0], offs)
    srv = CaseServer(["o", "o", "o"]); port = await srv.serve()
    rc.P3_DIR = d
    rc.F_RES = BrokenW()
    rc.F_EVT = open(os.path.join(d, "events.jsonl"), "a", buffering=1)
    rc.F_INF = open(os.path.join(d, "inflight.jsonl"), "a", buffering=1)
    rc.REQ_FD = open(rp, "rb")
    rc.new_state("acc-wf_results_stop", 3); rc.S["mem_budget"] = 1 << 40
    rc.HOST, rc.PORT = "127.0.0.1", port
    try:
        await rc.scheduler(plan)
        if rc.REG: await asyncio.gather(*list(rc.REG), return_exceptions=True)
        check("wf_results_stop", rc.S["stop_reason"] == "c5_write_failure_results",
              f"results.jsonl write failure stops new sends ({rc.S['stop_reason']})")
        check("wf_results_stop", rc.S["dispatched"] == 1,
              "stop happened after first terminal; later requests not dispatched")
    finally:
        srv.close()
    # non-core (inflight.jsonl) write bug must NOT stop
    class BrokenInf:
        def write(self, s): raise OSError("summary write bug (simulated)")
        def flush(self): pass
    d, rp, offs = build_case_dir("bug_noncore_continue", 3)
    plan = make_plan("bug_noncore_continue", [0.0, 0.5, 1.0], offs)
    srv = CaseServer(["o", "o", "o"]); port = await srv.serve()
    rc.P3_DIR = d
    rc.F_RES = open(os.path.join(d, "results.jsonl"), "a", buffering=1)
    rc.F_EVT = open(os.path.join(d, "events.jsonl"), "a", buffering=1)
    rc.F_INF = BrokenInf()
    rc.REQ_FD = open(rp, "rb")
    rc.new_state("acc-bug_noncore_continue", 3); rc.S["mem_budget"] = 1 << 40
    rc.HOST, rc.PORT = "127.0.0.1", port
    try:
        hk = asyncio.create_task(rc.housekeeping(plan))
        await rc.scheduler(plan)
        if rc.REG: await asyncio.gather(*list(rc.REG), return_exceptions=True)
        await asyncio.wait_for(hk, 20)
        rows = [json.loads(l) for l in open(os.path.join(d, "results.jsonl"))]
        evs = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"))]
        check("bug_noncore_continue", rc.S["stop_reason"] is None and len(rows) == 3
              and all(r["status"] == "completed" for r in rows),
              "inflight.jsonl write bug: run completed all requests")
        check("bug_noncore_continue", any(e["k"] == "bug_inflight_write" for e in evs),
              "bug logged as bug_inflight_write event")
    finally:
        srv.close()

async def g8_caps():
    print("\n== G8 cap / parameter adaptation ==")
    base = {"messages": [{"role": "user", "content": "x"}]}
    def B(**kw):
        b = dict(base); b.update(kw); return b
    cases = [
        ("mt_large", B(max_tokens=8192), True, {"max_tokens": 1024}),
        ("mt_small_kept", B(max_tokens=256), True, {"max_tokens": 256}),
        ("mc_only", B(max_completion_tokens=4096), True, {"max_completion_tokens": 1024}),
        ("both_min_consistent", B(max_tokens=2048, max_completion_tokens=512), True,
         {"max_tokens": 512, "max_completion_tokens": 512}),
        ("both_absent", B(), True, {"max_tokens": 1024}),
        ("both_null", B(max_tokens=None, max_completion_tokens=None), True, {"max_tokens": 1024}),
        ("mt_null_mc_valid", B(max_tokens=None, max_completion_tokens=3000), True,
         {"max_completion_tokens": 1024}),
        ("mt_invalid_only", B(max_tokens="large"), False, None),
        ("mc_negative", B(max_completion_tokens=-5), False, None),
        ("both_invalid", B(max_tokens="x", max_completion_tokens=0), False, None),
        ("mt_invalid_mc_valid", B(max_tokens="big", max_completion_tokens=700), True,
         {"max_tokens": 700, "max_completion_tokens": 700}),
        ("float_cap", B(max_tokens=1500.5), True, {"max_tokens": 1024}),
        ("mt_zero", B(max_tokens=0), False, None),
    ]
    for name, body, want_ok, want in cases:
        ok, nb, info = rc.adapt_body(body)
        check("cap_" + name, ok == want_ok, f"{name}: ok={ok} (want {want_ok})")
        if want_ok and want:
            check("cap_" + name, all(nb.get(k) == v for k, v in want.items())
                  and info["effective_cap"] == list(want.values())[0],
                  f"{name}: adapted to {want} (effective={info['effective_cap']})")
        if not want_ok:
            check("cap_" + name, info["anomaly"] is not None,
                  f"{name}: anomaly recorded: {info['anomaly']}")
            check("cap_" + name, info["orig_max_tokens"] == body.get("max_tokens")
                  and info["orig_max_completion_tokens"] == body.get("max_completion_tokens")
                  and nb.get("max_tokens") == body.get("max_tokens"),
                  "originals recorded verbatim, no cap invented on anomaly path")
    # merge semantics: sibling stream_options keys preserved, model forced
    ok, nb, info = rc.adapt_body(B(stream_options={"foo": 1}))
    check("cap_merge", ok and nb["stream_options"] == {"foo": 1, "include_usage": True},
          "include_usage merged without overriding sibling keys")
    check("cap_merge", nb["model"] == rc.MODEL_TARGET and nb["stream"] is True,
          "model mapped + stream forced")
    # anomaly at run_one level: never hits the wire, listed not dropped
    row, S, evs, d, srv = await run_single("anomaly_row_not_sent", "o", body={"max_tokens": "big"})
    check("anomaly_row_not_sent", row["status"] == "pre_send_param_anomaly" and row["sent"] is False,
          "invalid cap -> pre_send_param_anomaly, sent=false")
    check("anomaly_row_not_sent", srv.conns == 0, "no HTTP connection opened for anomaly row")
    check("anomaly_row_not_sent", S["pre_send_anomaly"] == 1 and S["sent"] == 0,
          "counted as pre-send anomaly, not as initiated call")

async def g9_scheduling():
    print("\n== G9 scheduling ==")
    rows, S, evs, d, plan, srv = await run_sched_case(
        "inflight_over_64", ["slow:0.4"] * 80, [0.0] * 80,
        patches={"T_SEND_WINDOW": 10.0, "GLOBAL_END_S": 20.0})
    check("inflight_over_64", S["dispatched"] == 80 and len(rows) == 80,
          "all 80 same-instant requests dispatched despite inflight>64")
    check("inflight_over_64", S["max_inflight"] >= 64, f"max_inflight={S['max_inflight']} (>=64 observed)")
    check("inflight_over_64", S["stop_reason"] is None, "no stop at high inflight")
    check("inflight_over_64", any(e["k"] == "obs_inflight_ge64" for e in evs),
          "inflight>=64 logged as observation event")
    check("inflight_over_64", all(r["status"] == "completed" for r in rows), "all completed")

    # lateness > 5s still dispatched (unit: plan offset far in the past)
    d2, rp2, offs2 = build_case_dir("late_still_sent", 1)
    plan2 = make_plan("late_still_sent", [0.0], offs2)
    s2 = CaseServer(["o"]); p2 = await s2.serve()
    rc.P3_DIR = d2
    rc.F_RES = open(os.path.join(d2, "results.jsonl"), "a", buffering=1)
    rc.F_EVT = open(os.path.join(d2, "events.jsonl"), "a", buffering=1)
    rc.F_INF = open(os.path.join(d2, "inflight.jsonl"), "a", buffering=1)
    rc.REQ_FD = open(rp2, "rb")
    rc.new_state("acc-late", 1); rc.S["mem_budget"] = 1 << 40
    rc.T0 = rc.mono() - 9.0          # plan offset 0 dispatched 9s "late"
    rc.HOST, rc.PORT = "127.0.0.1", p2
    await rc.run_one(0, plan2[0])
    r = json.loads(open(os.path.join(d2, "results.jsonl")).read())
    s2.close()
    check("late_still_sent", r["status"] == "completed" and r["dispatch_late_s"] > 5,
          f"late {r['dispatch_late_s']:.1f}s still sent & completed")
    check("late_still_sent", rc.S["stop_reason"] is None and rc.S["late_over_5s"] == 1,
          "lateness counted, never stopped")

    # t0 single-set; old warmup window rows counted as measurement
    rows, S, evs, d, plan, srv = await run_sched_case(
        "warmup_rows_counted", ["o"] * 3, [0.2, 0.6, 1.0],
        phases=["warmup", "warmup", "warmup"])
    check("warmup_rows_counted", all(r["source_phase"] == "warmup" and r["phase"] == "measurement"
                                     for r in rows), "source_phase kept, effective phase=measurement")
    check("warmup_rows_counted", S["term_ok"] == 3, "warmup-window requests counted in results")
    t0a = json.load(open(os.path.join(d, "run_start.json")))["t0_mono"]
    check("warmup_rows_counted", abs(t0a - rc.T0) < 1e-6 if rc.T0 else True,
          "t0 set once (no warmup->measurement reset)")

    # one terminal per row, exactly once
    ids = [r["record_id"] for r in rows]
    check("warmup_rows_counted", len(ids) == len(set(ids)) == S["term_seq"],
          "each record_id terminal exactly once")

    # send window: later request never dispatched + ledger reason
    rows, S, evs, d, plan, srv = await run_sched_case(
        "send_window_not_sent", ["o", "o"], [0.0, 10.0])
    check("send_window_not_sent", len(rows) == 1, "request beyond send window not dispatched")
    rc.P3_DIR = d; rc.write_ledger(plan)
    led = [json.loads(l) for l in open(os.path.join(d, "plan_ledger.jsonl"))]
    check("send_window_not_sent", led[1]["sent"] is False
          and led[1]["not_sent_reason"] == "send_window_ended_or_not_reached",
          f"ledger reason={led[1]['not_sent_reason']}")

    # drain deadline capped by global end: request still alive (drips to 8s
    # total) gets cancelled at the 3s global cap
    rows, S, evs, d, plan, srv = await run_sched_case(
        "drain_cancel_global_end", ["w"], [0.0],
        patches={"T_SEND_WINDOW": 2.0, "GLOBAL_END_S": 3.0, "DRAIN_MAX": 60.0}, with_hk=True)
    check("drain_cancel_global_end", rows and rows[0]["status"] == "cancelled",
          "in-flight at drain deadline cancelled")
    check("drain_cancel_global_end", rows[0].get("backend_completion") == "unknown",
          "cancelled row marked backend-unknown")
    st = json.load(open(os.path.join(d, "run_final_state.json")))
    check("drain_cancel_global_end", st["cancelled"] == 1, "final state counts the cancellation")

async def main():
    print(f"acceptance_v3 — loopback only, TEST mode={rc.TEST}, timeouts "
          f"{rc.T_CONNECT}/{rc.T_FIRST}/{rc.T_IDLE}/{rc.T_TOTAL}s")
    await g1_c2()
    await g2_continue()
    await g3_semantics()
    await g4_capture()
    await g5_deadlines()
    await g6_metering()
    await g7_write_failure()
    await g8_caps()
    await g9_scheduling()
    n_pass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n==== {n_pass}/{len(RESULTS)} checks passed ====")
    json.dump([{"case": c, "pass": ok, "check": m} for c, ok, m in RESULTS],
              open(os.path.join(HERE, "acceptance_v3_out.json"), "w"), indent=1, ensure_ascii=False)
    fails = [r for r in RESULTS if not r[1]]
    for c, _, m in fails: print("FAILED:", c, "-", m)
    sys.exit(0 if not fails else 1)

if __name__ == "__main__":
    asyncio.run(main())

```
### 附录 C 预扫脚本（pre_scan.py，全文）

```
#!/usr/bin/env python3
"""P3-5 pre-run scan — pure offline file reads, no network, no dispatch.
Verifies: plan linkage (selected <-> requests.jsonl <-> request_manifest.jsonl),
offset window, record_id uniqueness, per-body cap adaptation outcome (counts,
anomaly list), orig model distribution, hour/appid histogram, request sizes.
"""
import json, os, sys, hashlib
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
P3_TEST = os.environ.get("P3_TEST_MODE")
os.environ["P3_TEST_MODE"] = "0"          # production constants for the scan report
import replay_client_v3 as rc             # import-safe; nothing dispatches on import
if P3_TEST: os.environ["P3_TEST_MODE"] = P3_TEST

plan = [json.loads(l) for l in open(os.path.join(HERE, "selected_requests.jsonl"))]
fd = open(os.path.join(HERE, "data", "requests.jsonl"), "rb")
man = {}
for l in open(os.path.join(HERE, "data", "request_manifest.jsonl")):
    m = json.loads(l)
    man[m.get("record_id") or m.get("hash_id")] = m

out = {"n_plan": len(plan), "timeouts_s": {"connect": rc.T_CONNECT, "first": rc.T_FIRST,
        "idle": rc.T_IDLE, "total": rc.T_TOTAL, "send_window": rc.T_SEND_WINDOW,
        "global_end": rc.GLOBAL_END_S, "drain_max": rc.DRAIN_MAX},
       "TEST_mode": bool(rc.TEST), "target_model": rc.MODEL_TARGET}

ids = [r["record_id"] for r in plan]
out["record_id_unique"] = len(set(ids)) == len(ids)
offs = [r["offset_s"] for r in plan]
out["offset_range"] = [min(offs), max(offs)]
out["offsets_all_in_0_7200"] = all(0 <= o < 7200 for o in offs)
out["appid_counts"] = dict(Counter(r["appid"] for r in plan))
out["source_phase_counts"] = dict(Counter(r.get("phase") for r in plan))

anoms, cap_effective, orig_caps, orig_models, both_present, sizes = [], Counter(), Counter(), Counter(), 0, []
link_missing_manifest, link_bad_json = [], []
for i, r in enumerate(plan):
    try:
        fd.seek(r["req_offset"]); raw = fd.read(r["req_len"])
        b = json.loads(raw)["request_body"]
    except Exception as e:
        link_bad_json.append((r["record_id"], repr(e)[:80])); continue
    if r["record_id"] not in man and (r.get("hash_id") not in man):
        link_missing_manifest.append(r["record_id"])
    sizes.append(len(raw))
    orig_models[b.get("model")] += 1
    mt, mc = b.get("max_tokens", None), b.get("max_completion_tokens", None)
    if "max_tokens" in b and mt is not None and "max_completion_tokens" in b and mc is not None:
        both_present += 1
    orig_caps[(("max_tokens" if "max_tokens" in b and mt is not None else "-") +
               ("|max_completion_tokens" if "max_completion_tokens" in b and mc is not None else ""),
               str(mt if isinstance(mt, int) else mt), str(mc if isinstance(mc, int) else mc))] += 1
    ok, nb, info = rc.adapt_body(b)
    if not ok:
        anoms.append({"record_id": r["record_id"], "appid": r["appid"], "anomaly": info["anomaly"]})
    else:
        cap_effective[info["effective_cap"]] += 1

out["linkage"] = {"bad_json": link_bad_json[:10], "n_bad_json": len(link_bad_json),
                  "missing_in_manifest": link_missing_manifest[:10],
                  "n_missing_in_manifest": len(link_missing_manifest)}
out["cap_anomalies"] = {"n": len(anoms), "list": anoms}
out["effective_cap_distribution"] = dict(cap_effective)
out["orig_cap_field_patterns"] = {str(k): v for k, v in orig_caps.most_common(30)}
out["both_cap_fields_present_n"] = both_present
out["orig_model_distribution"] = dict(orig_models)
out["req_line_bytes"] = {"min": min(sizes), "p50": sorted(sizes)[len(sizes) // 2],
                         "max": max(sizes)}
hr = Counter()
for r in plan: hr[(r["appid"][-8:], int(r["offset_s"] // 3600))] += 1
out["planned_per_appid_hour"] = {f"{a[:8]}.. h{h}": n for (a, h), n in sorted(hr.items())}

json.dump(out, open(os.path.join(HERE, "pre_scan_out.json"), "w"), indent=1, ensure_ascii=False)
print(json.dumps({k: v for k, v in out.items() if k not in ("orig_cap_field_patterns",)},
                 indent=1, ensure_ascii=False))
print("orig cap patterns (top):")
for k, v in list(out["orig_cap_field_patterns"].items())[:12]: print("  ", k, v)
```

### 附录 D 分析脚本（analyze_p3_5.py，全文）

```
#!/usr/bin/env python3
"""P3-5 §8 offline analysis over the 2-hour replay artifacts — no network.
Reads (read-only): results.jsonl, selected_requests.jsonl, data/requests.jsonl,
events.jsonl, progress.json, run_final_state.json, plan_ledger.jsonl, pre_scan_out.json
Writes: analysis_p3_5_out.json, per_request_p3_5.tsv (this dir only).

Sections: accounting / TTFT / TPOT / KV / rate curves / cap-1024 effects /
A-B-hour-5min breakdowns / failure attribution / §8.3 high-pressure windows /
prefix families / conditional correlations / §9 digest inputs.
"""
import json, os, hashlib, statistics, sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
rows = [json.loads(l) for l in open(os.path.join(HERE, "results.jsonl"))]
plan = {json.loads(l)["record_id"]: json.loads(l)
        for l in open(os.path.join(HERE, "selected_requests.jsonl"))}
REQFD = open(os.path.join(HERE, "data", "requests.jsonl"), "rb")
final_state = json.load(open(os.path.join(HERE, "run_final_state.json"))) if os.path.exists(
    os.path.join(HERE, "run_final_state.json")) else {}
run_start = json.load(open(os.path.join(HERE, "run_start.json")))
ledger = [json.loads(l) for l in open(os.path.join(HERE, "plan_ledger.jsonl"))] if os.path.exists(
    os.path.join(HERE, "plan_ledger.jsonl")) else []
ev_counts = Counter()
if os.path.exists(os.path.join(HERE, "events.jsonl")):
    for l in open(os.path.join(HERE, "events.jsonl")):
        try: ev_counts[json.loads(l).get("k")] += 1
        except Exception: ev_counts["<unparseable>"] += 1

# ---------- timeline derivation (never sort events.jsonl)
for r in rows:
    r["_disp"] = plan[r["record_id"]]["offset_s"] + r["dispatch_dev_ms"] / 1000.0
    r["_term"] = r["_disp"] + (r.get("t_close_ms") or 0) / 1000.0
rows_term = sorted(rows, key=lambda r: r["_term"])
for i, r in enumerate(rows_term): r["_term_seq_obs"] = i + 1
def inflight_at(t):
    return sum(1 for q in rows if q["_disp"] <= t < q["_term"])
for r in rows: r["_infl"] = inflight_at(r["_disp"])

def pct(v, p):
    if not v: return None
    s = sorted(v); return round(s[min(len(s) - 1, int(p * (len(s) - 1)))], 3)
def med(v): return round(statistics.median(v), 3) if v else None
def mean(v): return round(statistics.mean(v), 3) if v else None

def spearman(x, y):
    if len(x) < 3: return None
    def rank(v):
        s = sorted(range(len(v)), key=lambda i: v[i]); rk = [0.0] * len(v); i = 0
        while i < len(s):
            j = i
            while j + 1 < len(s) and v[s[j + 1]] == v[s[i]]: j += 1
            for k in range(i, j + 1): rk[s[k]] = (i + j) / 2 + 1
            i = j + 1
        return rk
    rx, ry = rank(x), rank(y); mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else None
def perm_p(x, y, rho, n=2000, seed=7):
    if rho is None or len(x) < 4: return None
    import random; rnd = random.Random(seed); hits = 0
    for _ in range(n):
        y2 = y[:]; rnd.shuffle(y2)
        r2 = spearman(x, y2)
        if r2 is not None and abs(r2) >= abs(rho): hits += 1
    return round((hits + 1) / (n + 1), 4)

# ---------- 0 accounting
acc = {
    "plan_n": len(plan), "rows_n": len(rows),
    "record_id_dup": len(rows) - len(set(r["record_id"] for r in rows)),
    "status_counts": dict(Counter(r["status"] for r in rows)),
    "ledger": ({"sent": sum(1 for l in ledger if l["sent"]),
                "not_sent_reasons": dict(Counter(l["not_sent_reason"] for l in ledger if not l["sent"]))}
               if ledger else "plan_ledger.jsonl absent"),
    "final_state_subset": {k: final_state.get(k) for k in (
        "dispatched", "sent", "term_ok", "term_fail", "cancelled", "pre_send_anomaly",
        "usage_pair_ok", "usage_pair_bad", "max_inflight", "max_dev_ms", "late_over_5s",
        "max_late_s", "c2_would_trigger_count", "c2_would_trigger_first", "stop_reason",
        "truncated_len", "empty_out", "t_end_rel_s")},
    "event_kinds": dict(ev_counts),
    "run_meta": {"t0_wall_utc": run_start.get("t0_wall_utc"), "url": run_start.get("url"),
                 "timeouts_s": run_start.get("timeouts_s")},
}

# ---------- per-row derived
ok = [r for r in rows if r["status"] == "completed" and r.get("usage_final")]
for r in ok:
    u = r["usage_final"]
    r["_P"] = u.get("prompt_tokens"); r["_O"] = u.get("completion_tokens")
    cd = u.get("prompt_tokens_details") or {}
    r["_C"] = cd.get("cached_tokens")
    r["_U"] = (r["_P"] - r["_C"]) if isinstance(r["_P"], int) and isinstance(r["_C"], int) else None
    r["_CP"] = round(r["_C"] / r["_P"], 4) if isinstance(r["_P"], int) and r["_P"] and isinstance(r["_C"], int) and 0 <= r["_C"] <= r["_P"] else None
    r["_ttft_c"] = r.get("t_first_gen_ms")
    r["_ttft_s"] = u.get("ttft")
    r["_tpot_s"] = u.get("tpot")
    r["_tpot_c"] = (round((r["t_last_gen_ms"] - r["t_first_gen_ms"]) / (r["_O"] - 1), 3)
                    if r.get("t_last_gen_ms") is not None and r.get("t_first_gen_ms") is not None
                    and isinstance(r["_O"], int) and r["_O"] > 1 else None)
valid_pair = [r for r in ok if isinstance(r["_P"], int) and r["_P"] > 0
              and isinstance(r["_C"], int) and 0 <= r["_C"] <= r["_P"]]

def dist(v, unit=""):
    v = [x for x in v if isinstance(x, (int, float))]
    return {"n": len(v), "P50": med(v), "P90": pct(v, .9), "P99": pct(v, .99),
            "max": max(v) if v else None, "mean": mean(v), "unit": unit}

# ---------- 1 TTFT / 2 TPOT / 3 KV
ttft = {
    "client_first_generated_ms": dist([r["_ttft_c"] for r in ok], "ms"),
    "client_first_visible_ms": dist([r.get("t_first_visible_ms") for r in ok], "ms"),
    "server_usage_ttft_ms": {**dist([r["_ttft_s"] for r in ok], "ms (unit established in P3-4 call2)"),
                             "note": "server-reported, listed separately, not merged"},
    "first_gen_type_counts": dict(Counter(r.get("t_first_gen_type") for r in ok)),
    "by_ab": {ab: dist([r["_ttft_c"] for r in ok if r["ab"] == ab], "ms") for ab in "AB"},
    "by_hour": {h: dist([r["_ttft_c"] for r in ok if int(r["_disp"] // 3600) == h], "ms")
                for h in (0, 1)},
}
tpot = {
    "server_usage_tpot_ms": dist([r["_tpot_s"] for r in ok], "ms (unofficial unit)"),
    "client_estimate_ms_per_tok": {**dist([r["_tpot_c"] for r in ok], "ms/tok"),
        "method": "(t_last_gen - t_first_gen)/(completion_tokens-1)",
        "unusable_O_le_1": sum(1 for r in ok if not (isinstance(r["_O"], int) and r["_O"] > 1))},
    "by_ab": {ab: dist([r["_tpot_c"] for r in ok if r["ab"] == ab], "ms/tok") for ab in "AB"},
}
kv = {
    "valid_pairs_n": len(valid_pair), "invalid_or_missing_pairs_n": len(rows) - len(valid_pair),
    "sum_C": sum(r["_C"] for r in valid_pair), "sum_P": sum(r["_P"] for r in valid_pair),
    "kv_hit_ratio": round(sum(r["_C"] for r in valid_pair) / sum(r["_P"] for r in valid_pair), 4)
        if valid_pair else None,
    "C_zero_pairs_n": sum(1 for r in valid_pair if r["_C"] == 0),
    "CP_dist": dist([r["_CP"] for r in valid_pair]),
    "by_ab": {ab: {"n": len([r for r in valid_pair if r["ab"] == ab]),
                   "kv": round(sum(r["_C"] for r in valid_pair if r["ab"] == ab) /
                               sum(r["_P"] for r in valid_pair if r["ab"] == ab), 4)} for ab in "AB"},
    "by_hour": {h: round(sum(r["_C"] for r in valid_pair if int(r["_disp"] // 3600) == h) /
                         sum(r["_P"] for r in valid_pair if int(r["_disp"] // 3600) == h), 4)
                for h in (0, 1)},
    "note": "no zero-filling; only valid pairs (P>0 int, 0<=C<=P)",
}

# ---------- 4 rate curves
def bins(series, w):
    c = Counter()
    for t in series: c[int(t // w)] += 1
    return c
rate = {}
for w, tag in ((1, "1s"), (60, "60s"), (300, "300s")):
    planned = bins((p["offset_s"] for p in plan.values()), w)
    disp = bins((r["_disp"] for r in rows), w)
    comp = bins((r["_term"] for r in rows), w)
    peak_p = max(planned.values()) if planned else 0
    rate[tag] = {
        "planned_peak_per_bin": peak_p,
        "dispatched_peak_per_bin": max(disp.values()) if disp else 0,
        "completed_peak_per_bin": max(comp.values()) if comp else 0,
        "planned_top5": sorted(planned.items(), key=lambda x: -x[1])[:5],
        "bins_n": len(planned),
    }
    if w in (60, 300):
        rate[tag]["curve_planned"] = [planned.get(i, 0) for i in range(7200 // w)]
        rate[tag]["curve_dispatched"] = [disp.get(i, 0) for i in range(9000 // w + 1)]
        rate[tag]["curve_completed"] = [comp.get(i, 0) for i in range(9000 // w + 1)]
# token rates
tok = {}
for w in (60, 300):
    pin, uin, oout = Counter(), Counter(), Counter()
    for r in ok:
        b = int(r["_disp"] // w)
        if isinstance(r["_P"], int): pin[b] += r["_P"]
        if isinstance(r["_U"], int): uin[b] += r["_U"]
        ob = int(r["_term"] // w)
        if isinstance(r["_O"], int): oout[ob] += r["_O"]
    dur = run_start and 9000
    tok[f"{w}s"] = {
        "input_tok_per_s_peak": round(max(pin.values()) / w, 1) if pin else None,
        "uncached_U_per_s_peak": round(max(uin.values()) / w, 1) if uin else None,
        "output_tok_per_s_peak": round(max(oout.values()) / w, 1) if oout else None,
        "U_attribution_note": "U summed at DISPATCH bin of completed rows (post-hoc; failures carry no usage)",
        "curve_input_tok": [pin.get(i, 0) for i in range(7200 // w)],
        "curve_output_tok": [oout.get(i, 0) for i in range(9000 // w + 1)],
    }
tot_o = sum(r["_O"] for r in ok if isinstance(r["_O"], int))
run_dur = max(r["_term"] for r in rows) if rows else None
tok["overall"] = {"sum_O": tot_o, "sum_P": sum(r["_P"] for r in valid_pair),
                  "sum_U": sum(r["_U"] for r in ok if isinstance(r["_U"], int)),
                  "output_tok_per_s_overall": round(tot_o / run_dur, 2) if run_dur else None,
                  "completion_based": "sum(O)/max(terminal_time)"}

# ---------- 5 cap-1024 effects
Os = [r["_O"] for r in ok if isinstance(r["_O"], int)]
capfx = {
    "O_dist": dist(Os), "O_ge_1024_n": sum(1 for o in Os if o >= 1024),
    "O_ge_1024_share": round(sum(1 for o in Os if o >= 1024) / len(Os), 4) if Os else None,
    "finish_reason_counts": dict(Counter(r.get("finish_reason") for r in rows)),
    "empty_output_completed_n": sum(1 for r in rows if r.get("empty_output")),
    "effective_caps_all_1024": all((r.get("cap_adaptation") or {}).get("effective_cap") == 1024 for r in rows),
    "by_ab_O_p90": {ab: pct([r["_O"] for r in ok if r["ab"] == ab and isinstance(r["_O"], int)], .9) for ab in "AB"},
    "by_ab_length_share": {ab: round(sum(1 for r in ok if r["ab"] == ab and r.get("finish_reason") == "length") /
                                     max(1, sum(1 for r in ok if r["ab"] == ab)), 4) for ab in "AB"},
}

# ---------- 6 breakdowns + failures
brk = {"by_ab": {}, "by_hour": {}, "by_5min": {}}
for ab in "AB":
    g = [r for r in rows if r["ab"] == ab]
    go = [r for r in ok if r["ab"] == ab]
    brk["by_ab"][ab] = {"n": len(g), "completed": len(go),
        "fail_n": sum(1 for r in g if r["status"] != "completed" and r["status"] != "cancelled"),
        "fail_share_of_sent": round(sum(1 for r in g if r["status"] not in ("completed",)) / max(1, len(g)), 4),
        "ttft_P50_P90": [med([r["_ttft_c"] for r in go]), pct([r["_ttft_c"] for r in go], .9)],
        "tpot_client_P50": med([r["_tpot_c"] for r in go]),
        "kv": kv["by_ab"][ab]["kv"], "O_P50": med([r["_O"] for r in go if isinstance(r["_O"], int)])}
hourly = {}
for h in (0, 1):
    g = [r for r in rows if int(r["_disp"] // 3600) == h]
    go = [r for r in ok if int(r["_disp"] // 3600) == h]
    hourly[h] = {"n": len(g), "completed": len(go),
        "ttft_P50_P90": [med([r["_ttft_c"] for r in go]), pct([r["_ttft_c"] for r in go], .9)],
        "kv": kv["by_hour"][h], "inflight_mean": mean([r["_infl"] for r in g])}
brk["by_hour"] = hourly
fivemin = []
for b in range(0, 24):
    g = [r for r in rows if int(r["_disp"] // 300) == b]
    go = [r for r in ok if int(r["_disp"] // 300) == b]
    fivemin.append({"bin5m": b, "n": len(g), "ok": len(go),
        "ttft_P50": med([r["_ttft_c"] for r in go]),
        "kv": (round(sum(r["_C"] for r in go if r["_CP"] is not None) /
                     sum(r["_P"] for r in go if r["_CP"] is not None), 4)
               if any(r["_CP"] is not None for r in go) else None),
        "inflight_mean": mean([r["_infl"] for r in g]),
        "sum_U": sum(r["_U"] for r in go if isinstance(r["_U"], int))})
brk["by_5min"] = fivemin

def attribute(r):
    s, hs = r["status"], r.get("http_status")
    if s == "pre_send_param_anomaly": return "client"
    if s == "transport_error":
        e = (r.get("error") or "")
        return "client" if e.startswith("client:") else "network"
    if s == "http_error":
        if hs and 500 <= hs < 600: return "backend_service_via_gateway"
        return "url_gateway"
    if s == "api_error": return "backend_service"
    if s == "stream_incomplete": return "backend_service"
    if s == "timeout":
        return "network" if r.get("detail") == "upload_stall" else "backend_or_network_unclear"
    if s == "cancelled": return "not_reached_collection_cutoff"
    return "unknown"
fails = [r for r in rows if r["status"] != "completed"]
fail_tbl = []
for r in sorted(fails, key=lambda r: r["_disp"]):
    fail_tbl.append({
        "record_id": r["record_id"], "ab": r["ab"], "disp_s": round(r["_disp"], 1),
        "status": r["status"], "http_status": r.get("http_status"),
        "timeout_kind": r.get("timeout_kind"), "attr": attribute(r),
        "err_excerpt": (r.get("error") or r.get("error_body") or "")[:120],
        "body_capture": r.get("error_body_status"), "P": (r.get("usage_final") or {}).get("prompt_tokens")})
failures = {
    "n_not_completed": len(fails), "n_sent": final_state.get("sent", len(rows)),
    "fail_share_of_sent": round(len(fails) / max(1, final_state.get("sent", len(rows))), 4),
    "attribution_counts": dict(Counter(attribute(r) for r in fails)),
    "http_status_counts": dict(Counter(r.get("http_status") for r in fails if r.get("http_status"))),
    "detail_table": fail_tbl,
    "mapping_note": "client=client error; network=transport(connect/reset/refused, upload stall); "
                    "url_gateway=non-5xx http rejection; backend=5xx http, in-stream api_error, "
                    "stream_incomplete; timeouts(非upload)=backend_or_network_unclear; cancelled=cutoff",
}

# ---------- 7 §8.3 high-pressure windows (recomputed from the actual 2,911)
hp = {"note": "peaks recomputed from this run's actual plan/outcomes; not the old 42/72 estimates"}
planned60 = bins((p["offset_s"] for p in plan.values()), 60)
u60, o60 = Counter(), Counter()
for r in ok:
    if isinstance(r["_U"], int): u60[int(r["_disp"] // 60)] += r["_U"]
    if isinstance(r["_O"], int): o60[int(r["_term"] // 60)] += r["_O"]
def infl_at_bin_center(b):
    return inflight_at(b * 60 + 30)
infl60 = {b: infl_at_bin_center(b) for b in range(120)}
def win_metrics(b):
    g = [r for r in rows if b <= r["_disp"] // 60 < b + 1]
    go = [r for r in ok if b <= r["_disp"] // 60 < b + 1]
    return {"bin_min": b * 60, "n_disp": len(g), "n_ok": len(go),
            "ttft_P50_P90": [med([r["_ttft_c"] for r in go]), pct([r["_ttft_c"] for r in go], .9)],
            "tpot_P50": med([r["_tpot_c"] for r in go]),
            "kv": (round(sum(r["_C"] for r in go if r["_CP"] is not None) /
                         sum(r["_P"] for r in go if r["_CP"] is not None), 4)
                   if any(r["_CP"] is not None for r in go) else None),
            "avg_inflight": infl60.get(b)}
def trio(b):
    return {"pre": win_metrics(b - 1) if b - 1 >= 0 else None,
            "peak": win_metrics(b),
            "post": win_metrics(b + 1) if b + 1 < 120 else None}
hp["top3_by_planned_arrivals"] = [
    {"bin": b, "n": n, **trio(b)} for b, n in sorted(planned60.items(), key=lambda x: -x[1])[:3]]
hp["top3_by_U_arrival"] = [
    {"bin": b, "sum_U": n, **trio(b)} for b, n in sorted(u60.items(), key=lambda x: -x[1])[:3]]
hp["top3_by_output_burden"] = [
    {"bin": b, "sum_O": n, **trio(b)} for b, n in sorted(o60.items(), key=lambda x: -x[1])[:3]]
hp["top3_by_inflight"] = [
    {"bin": b, "inflight": n, **trio(b)} for b, n in sorted(infl60.items(), key=lambda x: -x[1])[:3]]
hp["inflight_overall"] = {"max": max(r["_infl"] for r in rows) if rows else None,
                          "mean": mean([r["_infl"] for r in rows])}
# conditional: TTFT by U-bin x inflight-bin (stated bins, n)
U_B = [(0, 8000), (8000, 30000), (30000, 80000), (80000, 10 ** 9)]
I_B = [(0, 8), (8, 32), (32, 10 ** 9)]
cond = []
for ulo, uhi in U_B:
    for ilo, ihi in I_B:
        g = [r for r in ok if r["_U"] is not None and ulo <= r["_U"] < uhi and ilo <= r["_infl"] < ihi]
        if len(g) >= 3:
            cond.append({"U_bin": [ulo, uhi], "infl_bin": [ilo, ihi], "n": len(g),
                         "ttft_P50_P90": [med([r["_ttft_c"] for r in g]), pct([r["_ttft_c"] for r in g], .9)]})
hp["conditional_TTFT_U_x_inflight"] = cond
allu = [r["_U"] for r in ok if r["_U"] is not None]
allt = [r["_ttft_c"] for r in ok if r["_U"] is not None]
rho_u = spearman(allu, allt)
corr = {"U_vs_TTFT": {"n": len(allu), "rho": round(rho_u, 3) if rho_u is not None else None,
                      "p_perm": perm_p(allu, allt, rho_u)},
        "inflight_vs_TTFT": {"rho": round(spearman([r["_infl"] for r in ok],
                                                   [r["_ttft_c"] for r in ok]) or 0, 3)},
        "inflight_vs_TTFT_within_U_bins": [
            {"U_bin": [ulo, uhi], "n": len(g),
             "rho": (round(spearman([r["_infl"] for r in g], [r["_ttft_c"] for r in g]), 3)
                     if len(g) >= 4 else None)}
            for ulo, uhi in U_B
            for g in [[r for r in ok if r["_U"] is not None and ulo <= r["_U"] < uhi]] if len(g) >= 3]}

# ---------- 8 prefix families
def prefix_key(rid):
    rec = plan[rid]
    REQFD.seek(rec["req_offset"]); b = json.loads(REQFD.read(rec["req_len"]))["request_body"]
    msgs = b.get("messages") or []
    return hashlib.sha256(json.dumps(msgs[:2], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
fam = defaultdict(list)
for r in rows:
    fam[(r["appid"], prefix_key(r["record_id"]))].append(r)
fam_out = []
for (appid, hk), members in fam.items():
    if len(members) < 2: continue
    members.sort(key=lambda r: r["_disp"])
    comp = [m for m in members if m["status"] == "completed" and m["_CP"] is not None]
    fam_out.append({"appid_tail": appid[-6:], "prefix_hash": hk, "n": len(members),
        "n_completed": len(comp),
        "first_CP_then": ([comp[0]["_CP"]] + [round(statistics.mean([m["_CP"] for m in comp[1:]]), 3)]) if len(comp) >= 2 else None,
        "first_ttft_then_ms": ([comp[0]["_ttft_c"], round(statistics.mean([m["_ttft_c"] for m in comp[1:]]))] if len(comp) >= 2 else None),
        "statuses": dict(Counter(m["status"] for m in members))})
fam_out.sort(key=lambda f: -f["n"])
fams = {"families_ge2": len(fam_out), "members_in_families": sum(f["n"] for f in fam_out),
        "largest": fam_out[0] if fam_out else None, "top10": fam_out[:10],
        "aggregate": None}
cps = [f["first_CP_then"] for f in fam_out if f["first_CP_then"]]
tts = [f["first_ttft_then_ms"] for f in fam_out if f["first_ttft_then_ms"]]
if cps:
    fams["aggregate"] = {
        "families_with_ge2_completed": len(cps),
        "first_CP_mean": round(statistics.mean(a[0] for a in cps), 3),
        "later_CP_mean": round(statistics.mean(a[1] for a in cps), 3),
        "first_ttft_mean_ms": round(statistics.mean(a[0] for a in tts), 0),
        "later_ttft_mean_ms": round(statistics.mean(a[1] for a in tts), 0)}

# ---------- 9 digest for report §9
q_digest = {
    "q1_reuse_value": {"kv_overall": kv["kv_hit_ratio"], "kv_by_ab": kv["by_ab"],
                       "families": fams["aggregate"], "C_zero_pairs": kv["C_zero_pairs_n"]},
    "q2_high_pressure": {"peaks": {k: [(w.get("bin"), w.get("n") or w.get("sum_U") or w.get("sum_O") or w.get("inflight"))
                                       for w in hp["top3_by_" + k]] for k in
                                   ("planned_arrivals", "U_arrival", "output_burden", "inflight")},
                         "conditional": cond, "corr": corr},
    "q3_kv_pressure": {"kv_by_hour": kv["by_hour"], "kv_by_5min_lowq": sorted(
        [b for b in fivemin if b["kv"] is not None], key=lambda b: b["kv"])[:5]},
    "q4_xpyd": brk["by_ab"],
    "q5_continue": {"failures": {k: v for k, v in failures.items() if k != "detail_table"},
                    "cap_effects": {k: capfx[k] for k in ("O_ge_1024_share", "finish_reason_counts",
                                                          "empty_output_completed_n")},
                    "ttft_overall": ttft["client_first_generated_ms"],
                    "run_completed_without_stop": final_state.get("stop_reason") is None},
}

out = {"accounting": acc, "ttft": ttft, "tpot": tpot, "kv": kv, "rates": rate,
       "token_rates": tok, "cap_effects": capfx, "breakdowns": brk, "failures": failures,
       "high_pressure": hp, "correlations": corr, "prefix_families": fams,
       "five_question_digest": q_digest}
json.dump(out, open(os.path.join(HERE, "analysis_p3_5_out.json"), "w"), indent=1, ensure_ascii=False)

# per-request TSV
COLS = ["rid", "ab", "disp_s", "hour", "status", "http", "P", "C", "U", "CP", "O",
        "ttft_cli_ms", "ttft_srv", "tpot_cli", "tpot_srv", "first_gen_type", "infl",
        "finish_reason", "empty_out", "dev_ms", "t_conn_ms", "t_upload_ms", "t_fb_ms",
        "req_bytes", "cap_eff", "term_seq", "attr"]
with open(os.path.join(HERE, "per_request_p3_5.tsv"), "w") as f:
    f.write("\t".join(COLS) + "\n")
    for r in sorted(rows, key=lambda r: r["_disp"]):
        f.write("\t".join(str(x) for x in [
            r["record_id"], r["ab"], round(r["_disp"], 2), int(r["_disp"] // 3600), r["status"],
            r.get("http_status"), r.get("_P"), r.get("_C"), r.get("_U"), r.get("_CP"), r.get("_O"),
            r.get("_ttft_c"), r.get("_ttft_s"), r.get("_tpot_c"), r.get("_tpot_s"),
            r.get("t_first_gen_type"), r["_infl"], r.get("finish_reason"), r.get("empty_output"),
            r.get("dispatch_dev_ms"), r.get("t_connect_done_ms"), r.get("t_upload_done_ms"),
            r.get("t_first_byte_ms"), r.get("req_bytes"),
            (r.get("cap_adaptation") or {}).get("effective_cap"), r.get("terminal_seq"),
            attribute(r)]) + "\n")

print(json.dumps({k: out[k] for k in ("accounting", "ttft", "tpot", "kv", "cap_effects")},
                 indent=1, ensure_ascii=False)[:4000])
print("\nfailures:", json.dumps(failures["attribution_counts"]), "| stop:", final_state.get("stop_reason"))
print("hp top by arrivals:", [(w["bin"], w["n"]) for w in hp["top3_by_planned_arrivals"]])
print("written: analysis_p3_5_out.json, per_request_p3_5.tsv")
```

---

**完整现场路径**：`/mnt/esfs/zhangxiyue/DSK_11.15/artifacts/maas_pilot/p3-5-20261116T033700Z/`（本报告位于该目录及 DSK 根目录）