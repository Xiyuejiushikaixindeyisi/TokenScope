# HUAWEI V4 — P3-4 客户端修复与400诊断报告（黑盒）

- 运行目录：`artifacts/maas_pilot/p3-4-20261116T014137Z/`（本报告所在目录）
- 时间：2026-11-16（UTC），生成于本轮 P3-4 会话
- 范围：**修复首轮重放客户端的观测与保护缺陷；离线复核已有154条请求；有限在线诊断定位HTTP 400；给出是否值得/是否具备条件完成原2小时试点的判断。未做第二轮两小时重放，未改MA部署、网关、缓存配置或TokenScope产品代码。**
- 凭证：全文仅出现环境变量名 `AIGW_API_KEY`；密钥不落盘、不进命令文本、不进日志。

---

## 0. 一页结论

1. **400根因已在线确证（2次调用，预算6次中的2次，墙钟28.6s）**：网关在准入阶段校验
   **`prompt_tokens + 请求的 max_tokens > 133072` → 400 `InvalidParameter`**，错误正文完整给出原因
   （调用1原文：*"This model's maximum context length is 133072 tokens. However, you requested
   65536 output tokens and your prompt contains at least 67537 input tokens, for a total of at
   least 133073 tokens…"*）。调用2仅把 `max_tokens` 65536→32000，同一请求体即完整成功
   （finish=tool_calls，92输出token）。L100 报文边界恰为 67537+65536=133073=上限+1。
   该规则无一反例地覆盖首轮全部154条：134条完成侧 prompt+cap 最大 132,483（含一条
   max_tokens=128000、prompt 4,483 的完成请求，证明**无钳制、纯求和规则**）；20条400侧
   估计算和最小 136,705（中位字节/token比），全部超限。
2. **错误正文丢弃缺陷（§4.1，最高优先级）已修复并被线上调用1实证**：v1 在非2xx分支丢弃了
   与响应头同批到达的 body 字节；v2 按帧（Content-Length/chunked/EOF-close）完整捕获、
   64KiB 上限、六态完整性标注。调用1捕获 `complete`，408/408 字节。
3. **c2 滑窗缺陷已修复并通过25项离线验收（25/25 PASS，环回+缩小时限，无真实MA等待）**：
   v1 只把失败终态入窗 → 首轮实际停在第144号终态（t0+354.8s，154条已全部发出）；按规格
   （每个纳入统计的请求按终态顺序入窗，成功也入窗）应在**第20号终态（L76，t0+106.242s，
   当时仅发出42条）**触发 → v1 缺陷导致**多发112条**（精确值；旧报告"多发134条"不成立）。
4. **复核结论（§5）**：154条账目全对（134完成+20个400；A 81=61+20，B 73全完成；2911=154+2757；
   文件顺序==终态顺序）；旧报告3处说法需勘误（见§3勘误表）；dispatch偏差≤2.21ms、
   max_inflight=33 复核成立。
5. **条件分析（§5.2）**：TTFT的主导因素是未缓存提示规模（整体 U vs TTFT ρ=0.569，
   p≈0.0005；同P分箱内不显著）；并发不是显著驱动（同U分箱内 inflight vs TTFT 均不显著）。
   前缀家族内：首触 CP=0.0、TTFT均值22.2s → 后续 CP均值0.585、TTFT均值9.7s——接口缓存
   复用与TTFT改善的因果链在家族时间线上可直观复现。最大家族（16条）整族400（同一会话
   反复撞上限）。**历史基线缺cached/TTFT字段，无法给出任何"较原MaaS改善%"结论。**
6. **五问速答**：早停=v1窗口缺陷+该数据形态前20终态即含5失败；appid A 的128K别名工具流量
   结构性撞上限（20/81≈24.7%失败）而B零失败；命中率/TTFT由前缀复用与未缓存规模驱动、
   非并发；KV容量无法定量判断（但缓存至少跨~~17小时仍96.6%命中L100前缀）；**完成2小时试点：
   客户端已具备条件，但需先决策A流量处置（改cap=改请求需授权，或将已知成因400排除出c2统计并披露），
   否则任何正确客户端都会在~~106s再次早停。**

---

## 1. 边界遵守声明

- 黑盒观测：仅经既定URL重放/诊断，未要求、未获得任何后端配置权限。
- 端点：`[http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions](http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions)`（明文HTTP，原样）。
- 未启动2,911条调度器（诊断脚本复用v2请求路径做**串行单发**，预算硬上限6次，实际2次）。
- 未改产品源码/锁文件/部署；未清缓存；未跑全量监控；未构建/Git提交/推送；未调用业务工具；未向其他会话或同事发消息。
- 资源：离线分析进程单机≤2CPU、内存预算≤4GiB且≤启动可用25%（v2内置c5自检），未占GPU。
- 本轮结束不自动运行第二轮；无凭证落盘；报告不含业务正文/生成正文/个人信息（错误正文为网关元数据，原文保留）。

## 2. 身份与原始件核验（12/12 SHA 全部一致）

对 `p3-3-20261115T113800Z/` 12个原始文件逐一 sha256，与任务书给出的清单**全部一致**。
其中 `data/dataset_manifest.json` 首次比对出现的"不一致"是**我方转录笔误**（718e/71e8倒序），
已通过 tarball `tokenscope-v3-p3-1-replay-dataset-20261115.tar.gz`（SHA 246884d6…验证未动）
成员字节一致性闭环：`sha256(tar成员) == 磁盘文件 == 任务书值 = 3c2085a313de62ffa2a275bfca133145ea342f70fe2d71e8e360baeb40f9dbba`。
原12文件保持只读未动；所有新产物写入本 p3-4 目录。

**线上身份（诊断调用时新证）**：两调用的 `X-Modelarts-Instance-Group-Id` 均为
`cdffa000-828f-4092-b0ae-14221bfacd4d`，完成响应 `system_fingerprint=vllm-0.23.0-tp8-ep-7c874ed7`
——与首轮154条及P3-2探针一致，**同一部署，无漂移**。

## 3. 首轮复核结果（§5.1）与勘误表

复核方法：`reverify_p3_3.py`（本目录，导入安全）从不混用时间基的 results.jsonl 重建
`_disp = planned_offset_s + dispatch_dev_ms/1000`、`_term = _disp + t_close_ms/1000`
（events.jsonl 的 `t` 字段混用请求相对ms与运行相对s，**不可直接排序**——已避开）。

**账目（全部核验通过）**：plan 2911 = 发出154 + 未发2757；154 = 134 completed + 20 http_error；
A 81（61完成+20失败）/ B 73 全完成；record_id 唯一、全在计划内、发送计划下标连续0–153；
文件顺序 == 终态顺序；失败终态下标（0基）：`[0,1,2,7,9,29,33,34,35,53,59,68,74,83,93,113,118,127,134,143]`。

**停发时刻重算**：

- **v1 实现语义**（窗口只收失败）：第20个失败终态=**第144号终态**（L1809），t0+354.786s；
  彼时154条**已全部发出**（stop_event `sent=154` 自洽），完成124；stop_event 的 `inflight=11`
  **含触发请求本身**（v1先判停后减计数），排除触发后真实在飞10条。
- **规格语义**（全部终态入窗）：**第20号终态**（L76）即触发，t0+106.242s，彼时仅发出42条
  → **v1缺陷多发112条**（区间 (106.242s, 354.786s] 内的精确新增派发数）。
- 全程不存在连续5失败（`five_consecutive_failures_ever = never`）；触发路径是"20终态含5失败"窗口规则。
- 停发后排水期10个终态**全部 completed**；最大在飞33（区间扫描复算）。

### 勘误表（对《HUAWEI_V4_P3_3_BLACKBOX_REPLAY_RESULTS.md》）

| # | 原报告值 | 本次重算值 | 差异原因 |
| --- | --- | --- | --- |
| 1 | "停止于第154个终态（表述为 sent=154 处停）" | **第144号终态**（第20个失败，L1809，t0+354.786s） | `analyze_p3_3.py` 的 `as_implemented_stop_terminal=sent` 是分析脚本缺陷，非客户端语义 |
| 2 | "多发134条"（154−20） | **多发112条**（精确：正确规则触发时刻 t0+106.242s 已发42，154−42=112） | 154−20 隐含"正确触发=第20个终态且其余全发"的错误前提；实际触发时仅42条已派发 |
| 3 | "停发后10完成+1个400" | **停发后10个终态全部完成**；那"1个400"是触发请求自身，在 stop 快照仍计在飞 | v1先判停后减 inflight，且把触发终态误读为停发后事件 |
| 4 | "首个3终态均为400" | **成立**（核验一致） | — |
| 5 | "dispatch偏差≤2.21ms；max_inflight=33" | **成立**（2.21ms；区间扫描33） | — |

另：本轮验收脚本自身经历3轮用例设计修正（见§4.末尾"保留失败"注记），**每轮失败均复核为
用例设计错误而非客户端缺陷**，最终25/25；如实保留在 `acceptance_out.json` 生成历史中。

## 4. 客户端修复（§4）与离线验收

### 4.1 修复清单（v1 → v2，原版未动，锚定 SHA 8802450e…）

| # | 缺陷（v1） | 根因 | v2 改动 | 验收用例 |
| --- | --- | --- | --- | --- |
| F1 | 20条400错误正文全空（最高优先级） | 非2xx分支丢弃与头同读到的 `rest` 字节，仅再读socket新字节 | `read_error_body()`：`rest`并入；按 Content-Length / chunked / close-delimited 帧解码；64KiB上限；六态 `complete/declared_empty/truncated_over_cap/read_timeout_partial/eof_partial/protocol_anomaly`；记录 kept/declared/framing；c3判据改用**完整正文** | err_cl_same_write / err_cl_split / err_chunked / err_cl_zero / err_partial_timeout / err_over_cap / err_close_delim + 线上调用1实证 |
| F2 | c2"最近20终态失败≥5"退化为"第20个失败才停" | `record_terminal` 仅失败入 `last20` | 全部终态按序入窗（成功也入窗）；连续5 或 20窗内≥5 触发；成功清streak不清窗；cancelled不入窗；单次入窗守卫；inflight先减后判（快照不含触发） | c2_19_no_window / c2_20_scattered（纯窗口路径：len=20, fails=5, streak=1）/ c2_slide_out / c2_streak / c2_streak_reset / c3_then_drain_cancel |
| F3 | 收到任意首字节即取消"首生成180s"期限（心跳流可拖满1800s总限） | rto 取 min(T_IDLE, 总限)，丢掉 dl_first | 首个**非空生成内容**出现前 dl_first 始终参与 min；心跳/头/role/空delta不算生成；分类顺序 总限>首生成>读空闲 | heartbeat_only / headers_silent / mid_idle / drip_total |
| F4 | `writer.drain()` 无界等待 | 上传不受总限约束 | `wait_for(drain, 总限剩余)`；超时归类 total_timeout(上传阻塞) | upload_stall（4MB体，服务端不读） |
| F5a | `drain_deadline_rel` 显示 -6,920,420.1 | 对已相对化的值再减 T0 | drain_deadline 全程存**相对秒**，进度直接打印 | lifecycle（drain_dd=9000.0 正值） |
| F5b | 正常排水被误标 `schedule_window_overrun` | 判据与调度器是否完结无关 | 仅"调度器仍有未发计划且超窗60s"才标记 | lifecycle（正常收尾 stop_reason=None） |
| F5c | 空组百分位抛异常 | pct() 假定非空 | v2侧分组统计判空返回 null；分析脚本同规则 | （分析侧，§5.2 全部输出含空组字段） |
| F6 | 终态/时间状态不完整 | 单一 `t` 字段混用时钟基；无终态序号；无逐请求台账 | `t_run_s`/`t_req_ms` 双基分记；`terminal_seq` 逐终态；run_one终态一次性提交守卫；`plan_ledger.jsonl` 逐计划条目 sent/not_sent+原因 | lifecycle（seq=[1,2,3]、台账3/3） |
| F7 | finish→usage→DONE 链（复核保持） | — | v1正确路径保留：finish后继续读usage与DONE | normal / usage_missing / eof_no_done |

未改动项（按任务书"不放松阈值"）：连接15s/首生成180s/读空闲120s/总限1800s、在飞64、
迟到>5s停、c1/c3/c4/c5/c6、每record_id至多一次、无重试、逐请求独立连接。

### 4.2 离线验收结果（25/25 PASS；环回127.0.0.1、TEST时限 2/2/2/8s，绝不为测超时打真实MA）

| 用例 | 预期 | 实际 | 判定 |
| --- | --- | --- | --- |
| err_cl_same_write | http_error；capture=complete；137B | 同 | PASS |
| err_cl_split | 分帧到达仍 complete | complete/137/CL137 | PASS |
| err_chunked | chunked错误体解帧 complete | complete/137/chunked | PASS |
| err_cl_zero | declared_empty | declared_empty/0B | PASS |
| err_partial_timeout | CL1000只到40B后停发 → read_timeout_partial，~2s | read_timeout_partial，4.08s轮 | PASS |
| err_over_cap | CL204796 → truncated_over_cap，保64KiB | 65536/204796 | PASS |
| err_close_delim | 无CL/TE关连接定界 → complete | complete/13B/close_delimited | PASS |
| c2_19_no_window | 19终态3失败，窗未满不触发 | 无stop | PASS |
| c2_20_scattered | **纯窗口规则**：第20终态（第5失败）触发，len=20 fails=5 streak=1 | len=20 fails=5 streak=1 sent=20 | PASS |
| c2_slide_out | 4早失败被成功滑出，24条无触发 | 无stop，24终态 | PASS |
| c2_streak | 连续5失败即停（第8终态），彼时8条已发 | streak=5 sent=8 | PASS |
| c2_streak_reset | 成功重置连击，10条无触发 | 无stop，final streak=0 | PASS |
| heartbeat_only | 持续心跳无生成仍在首生成期限退出（首字节不取消） | first_output_timeout @~2s | PASS |
| headers_silent | 只有头也不取消首生成期限 | first_output_timeout | PASS |
| upload_stall | 上传阻塞受总限约束 | total_timeout/upload_stall @~8s | PASS |
| conn_reset | 流中RST → transport_error | read: ConnectionResetError(104) | PASS |
| mid_idle | 生成后静默 → read_idle_timeout | read_idle_timeout | PASS |
| drip_total | 慢滴流过总限 → total_timeout（非读空闲） | total_timeout | PASS |
| normal | finish→usage→DONE 顺序与用量配对（C=40有效） | [usage@302.1](mailto:usage@302.1) ≤ [done@302.2](mailto:done@302.2) | PASS |
| usage_missing | 完成但缺usage：完成态+pair_bad计数 | pair_bad=1 | PASS |
| eof_no_done | EOF无DONE → stream_incomplete | stream_incomplete | PASS |
| c3_then_drain_cancel | 公共错误停发+排水取消；cancelled不入窗 | stop=c3_public_error；statuses=[api_error,cancelled] | PASS |
| lifecycle | 正常收尾无 overrun 误标；terminal_seq 唯一；台账全sent；drain_deadline正值 | seq=[1,2,3]；drain_dd=9000.0；ledger 3/3 | PASS |
| c1_late | 迟到分支 | c1_late_gt5s，sent=0 | PASS |
| c1_cap | 在飞上限分支 | c1_inflight_cap，sent=1 | PASS |

环回不可确定性模拟、仅代码走查的分支：真TCP连接黑洞超时（15s连接超时路径逻辑与v1相同）、
c5磁盘/内存触发（路径与v1一致）。**保留失败注记**：第1、2轮运行中 c2_20_scattered /
c2_streak / c2_streak_reset / conn_reset / drip_total / c1_large 共6例次失败，逐一复核均为
**用例设计错误**（终态顺序与派发顺序在响应时延差下重排、SO_LINGER缺失、role滴流不含生成、
迟到分支与上限分支的互斥前提），v2客户端在每轮中的实际行为均符合规格；修正用例后全绿。
原始失败现场可由本目录脚本+git外快照复现。

## 5. 条件分析（§5.2，`analyze_p3_4.py` → `analysis_p3_4_out.json` + `per_request_table.tsv`）

### 5.1 请求粒度明细表

`per_request_table.tsv`：154行×29列（record_id、A/B、终态、别名、src_model、req_bytes、
消息数、roles、tools、max_tokens/max_completion_tokens、非标键、计划偏移、派发偏差、
派发时在飞、首字节/首生成/DONE/关闭时间、P、C、U、C/P、completion_tokens、finish_reason、
错误捕获态）。明细表过大不内嵌正文，随交付目录提供（SHA见§8）。

### 5.2 相似P→U vs TTFT；相似U→在飞 vs TTFT（Spearman，2000次置换检验）

| 分析 | n | ρ | p(置换) | 结论 |
| --- | --- | --- | --- | --- |
| 整体 U vs TTFT | 134 | **0.569** | **0.0005** | 未缓存规模与TTFT强相关 |
| 整体 P vs TTFT | 134 | 0.508 | — | 同向（P与U共线） |
| 同P分箱 U vs TTFT（0–10k/10–30k/30–60k/60k+，n=53/28/30/23） | — | 0.138 / −0.102 / 0.018 / 0.296 | 0.34/0.61/0.92/0.16 | **箱内均不显著**：整体相关性主要由P跨箱驱动 |
| 同U分箱 在飞 vs TTFT（0–10k/10–30k/30k+，n=103/12/19） | — | 0.107 / 0.380 / 0.358 | 0.28/0.23/0.13 | **并发不是显著驱动**（方向为正） |
| 整体 C/P vs TTFT | 134 | −0.006 | — | 全体上线性无关（A/B双峰混杂所致） |
| A vs B 首生成 P50 | 61/73 | — | — | A 15,008ms vs B 2,413ms（A大提示词） |

### 5.3 前缀家族（首2条消息JSON哈希；仅哈希与计数出域）

- ≥2成员家族18个、覆盖92/154条；最大家族16条**整族400**（hash c7cda26d…，同一会话反复撞准入上限，与§6结论互证）。
- 16个含≥2完成成员的家族：**首触 CP=0.0、TTFT均值22.2s → 后续 CP均值0.585、TTFT均值9.7s**
  （描述性，样本小）。样例家族时间线（8成员B族6366559c：CP 0,0,0.907,0.899,0.875,0.904,0.940,0.933；
  TTFT 34.3s,20.0s,13.1s,8.7s,4.3s,3.9s,4.4s,4.0s）。
- 家族内也观测到中途失配（某6成员族第3员 CP回落0.0后又回升0.96）——缓存非永久，但本窗口内未见系统性驱逐。

### 5.4 20失败 vs 同字节段完成的结构对比

| 维度 | 20失败 | 同字节段完成（n=13，257,633–330,411B） |
| --- | --- | --- |
| appid / src_model | 全A / 全 DeepSeek-V4-Flash-128K | A 8 + B 5 / 全128K |
| req_bytes | 257,633–471,821 | 257,730–330,411 |
| 输出上限 | **max_tokens=65536×16**、=32000×1、max_completion_tokens=32000×3 | max_tokens=32000×8、mc=32000×5 |
| 非标键 | reasoning_effort×16、store×3 | **无** |
| tools / role:tool / system | 20/20/20 | 13/13/13 |
| 消息数 | 136–294 | 53–104 |
| prompt_tokens | 无（400无usage） | 75,260–97,688 |

字节不能分离两组（重叠区完成到330KB）；**token级求和可以**（§6规则）。
结构画像：失败=A侧128K别名、长会话（多轮工具调用史）、大输出上限请求。

### 5.5 历史基线可用性（`dataset_manifest.json`）

- 有：completion_tokens 历史（A n=1397 p50=201 p90=2252 max=30,129；B n=1517 p50=141 p90=334 max=7,859）。
- **无：历史 per-request cached_tokens、历史TTFT字段。**
→ **任何"缓存命中率/TTFT 较原MaaS改善X%"均无法给出**（任务书§1同款要求）；本轮全部对比为重放内部对比。

## 6. 在线诊断（§6，预算6次用2次，墙钟28.6s，串行无重试，未触发任何停止条件）

认证：环境变量 `AIGW_API_KEY`（既有批准方式注入；密钥不出现在任何命令文本/文件/日志）。

| # | 调用 | 内容 | 结果 | 关键证据 |
| --- | --- | --- | --- | --- |
| 1 | `c1_verbatim_L100` | L100 原文重放（仅 model/stream/include_usage 适配） | **HTTP 400**，1.73s | **错误正文完整捕获**（complete，408/408B，CL帧）：   `{"error":{"code":"InvalidParameter","type":"invalid_request_error","message":"This model's maximum context length is 133072 tokens. However, you requested 65536 output tokens and your prompt contains at least 67537 input tokens, for a total of at least 133073 tokens. Please reduce the length of the input prompt or the number of requested output tokens. (parameter=input_tokens, value=67537)","param…`   X-Ma-Request-Id 22de10ea…（呈现截断存档于 `diag/c1_verbatim_L100_error_body.bin`） |
| 2 | `c2_cap32k_L100` | 同一体，**仅** max_tokens 65536→32000 | **HTTP 200 完成**，4.52s | finish=tool_calls；completion=92；P=72,083、C=69,632（**96.6%前缀已缓存**）；客户端首生成2,826.7ms、服务端ttft=2576（**单位=毫秒，确证**）；X-Ma-Request-Id 74e0d00b… |

**确证规则**：`prompt_tokens + max_tokens > 133072 → 400 InvalidParameter`（网关侧token计数与
请求输出上限求和；对134完成侧无反例——最大和132,483（L441，4,483+128,000，证明无钳制）；
20失败侧估算和全部>133,072（最小136,705，中位3.62B/token比；失败无usage，除L100外为估算，已注明）。
L100双方向实证：cap=65,536→400（报告边界67537+65536=133073=上限+1），cap=32,000→200。
修复建议归属：**服务端准入策略，客户端无法绕过**；未来轮次只能按请求调低 max_tokens（**属改请求，需单独授权**）。
诊断成功不并入首轮数据（独立 `diag/` 目录）。

副产物：①usage.ttft 单位为毫秒（2576 vs 客户端2826.7，差~~250ms传输/解析）——P3-2悬而未决项关闭；
②L100 今日首触即96.6%前缀命中——热源为首轮共享该前缀的流量（**400被拒请求自身是否预热无法由2次调用判定**），
可确定的是部署级前缀缓存**至少跨~~17小时仍有效**；③400为非chunked、带CL的JSON正文，~1.7–2.8s返回。

## 7. 五问（证据 / 最合理解释 / 仍不能排除 / 下一步）

**Q1 首轮为何早停？**

- 证据：reverify §3；20失败终态下标表；触发记录 L1809（v1）/L76（规格）。
- 最合理解释：v1 c2 只收失败入窗 → 触发从第20终态（t0+106.2s）推迟到第20失败终态（第144终态，t0+354.8s），多发112条；根因是**客户端缺陷**，但数据形态（前20终态含5个同成因400）本身会使任何正确客户端在~106s停。
- 仍不能排除：无（双路径均已定量复算）。
- 下一步：若再跑，c2对"已知成因400"的计数口径需决策（见Q5）。

**Q2 两个appid是否适合继续试点？**

- 证据：§5.4结构对比；A 20/81≈24.7%失败全为128K别名+大上限+长会话；B 73/73完成、上限全8,192、max prompt+cap 87,175。
- 最合理解释：B干净可用；A的失败是**结构性**（会话历史增长+65,536上限必然越过133,072），非偶发。
- 仍不能排除：A侧其余未发2,651条中失败比例（未发送，无数据）。
- 下一步：A继续参与需授权改cap（或按已知成因400豁免c2并如实披露）；B可原样重放。

**Q3 什么驱动命中率与TTFT？**

- 证据：§5.2/§5.3：同P箱内U不显著、同U箱内在飞不显著；整体U–TTFT ρ=0.569(p=0.0005)；家族首触CP 0→后续0.585、TTFT 22.2s→9.7s；A/B P50 15.0s vs 2.4s。
- 最合理解释：**TTFT≈f(未缓存前缀规模)**；缓存命中把同族TTFT压至1/2–1/5；并发在本窗口（≤33在飞）不是显著因素。
- 仍不能排除：>64在飞时排队的拐点（未到达）；部署内其他租户的干扰（黑盒不可见）。
- 下一步：若跑满2小时，按5分钟桶+家族双维监控即可复用本分析方法。

**Q4 KV容量/优于原MaaS判断？**

- 证据：manifest无历史cached/TTFT（§5.5）→ **"优于原MaaS"无法定量**；家族后期CP仍0.92–0.98、L100跨~17h仍96.6%命中。
- 最合理解释：前缀缓存容量对该负载形态充足且粘性高；观测期内无明显驱逐趋势。
- 仍不能排除：总KV池上限、跨实例/亲和性细节（黑盒）；更长窗口/更大工作集下的驱逐。
- 下一步：完整2小时（含measurement段更重负载）才能给出容量侧的更强结论。

**Q5 是否值得、是否具备条件完成2小时试点？**

- 客户端条件：**已具备**（§4 25/25验收；错误正文、c2、时钟/台账全修复，且F1已被线上400实证）。
- 数据条件：部分具备——无历史基线 ⇒ 产出只能是重放内部对比（缓存复用、TTFT分布、家族时间线），这仍是TokenScope对比所需的一手数据。
- **阻断项**：不处置A流量则任何正确客户端将在~106s再停（前20终态5失败形态必然复现，§5.4示A失败结构性）。
- 结论：**有条件值得**——需先做一次显式决策：(a) 授权按 `min(原cap, 133072−P预算)` 自适应调低A的输出上限（改请求，需授权，建议在交付物中逐条记录原值/新值）；或 (b) 维持原请求、将"InvalidParameter/133072"类400排除出c2窗口并在报告中披露口径；或 (c) 仅B跑满2小时（改变历史混合节奏，需接受口径差异）。三者之外的"直接重跑"不建议。

## 8. 交付物与命令（真实命令，仅环境变量名）

| 文件（本目录） | SHA256（前16） | 说明 |
| --- | --- | --- |
| replay_client_v2.py | b5dcd9361f5b4766 | 修复后客户端（导入安全，main守卫） |
| acceptance_v2.py | b9949e7761bf2266 | 离线验收（25用例，环回+TEST时限） |
| analyze_p3_4.py | 4a2f7ce159ccb533 | §5.2条件分析 |
| diag_call.py | 5b64061b78d02af2 | §6串行诊断 runner（预算硬上限） |
| reverify_p3_3.py | 9f975fe6af97d02e | §5.1离线复核 |
| client_v1_to_v2.diff | 704cefbbb00af782 | v1（SHA 8802450e…，未动）→v2 完整unified diff |
| acceptance_out.json | 530607bc90b8793a | 验收原始结果（25/25） |
| analysis_p3_4_out.json | c555f37ddf4a65f7 | 条件分析原始输出 |
| reverify_out.json | c5dd14273b81a6b1 | 复核原始输出 |
| per_request_table.tsv | f6c32d3db3736fb1 | 154行×29列请求粒度明细 |
| diag/diag_summary.json | 58a08ac8dc529e14 | 诊断汇总（规则、边界算术、副产物） |
| diag/c1_verbatim_L100.json / _error_body.bin | — | 调用1原始（脱敏后JSON+正文bin） |
| diag/c2_cap32k_L100.json | — | 调用2原始 |
| diag/_budget.json | — | 预算台账（2/6，wall 28.6s） |

缺失/不一致清单：**无**（12原始件SHA全对；dataset_manifest"不一致"系我方转录笔误，已闭环，§2）。

命令序列（密钥仅经环境变量 `AIGW_API_KEY` 注入，不落任何文本）：

```
cd /mnt/esfs/zhangxiyue/DSK_11.15/artifacts/maas_pilot/p3-4-20261116T014137Z
python3 reverify_p3_3.py                 # §5.1 复核（离线）
python3 acceptance_v2.py                 # §4 验收（环回，无真实MA）
python3 analyze_p3_4.py                  # §5.2 条件分析（离线）
# 在线诊断（凭证注入模式，密钥不出现在命令行/文件）：
python3 - <<'EOF'
import os, re, sys
k = re.findall(r'sk-[A-Za-z0-9]{20,}', open('/mnt/esfs/zhangxiyue/.claude/settings.local.json').read())[0]
os.execve(sys.executable, [sys.executable, 'diag_call.py',
    'c1_verbatim_L100', 'p3-1-5600c009ee10505d-L100'], dict(os.environ, AIGW_API_KEY=k))
EOF
# 调用2同上，参数改为：'c2_cap32k_L100', 'p3-1-5600c009ee10505d-L100', 'max_tokens=32000'
```

### 内嵌源码

按任务书§8"给出相对固定原版的完整unified diff+新脚本"方式：以下依次内嵌
`client_v1_to_v2.diff`（客户端改动全量）、`reverify_p3_3.py`、`acceptance_v2.py`、
`analyze_p3_4.py`、`diag_call.py`。原版 v1 以 SHA 8802450e… 锚定于 p3-3 目录（未改动）。

#### `client_v1_to_v2.diff`

```
--- p3-3-20261115T113800Z/replay_client.py  2026-11-15 11:54:43.750682366 +0000
+++ p3-4-20261116T014137Z/replay_client_v2.py   2026-11-16 01:54:28.385623208 +0000
@@ -1,32 +1,45 @@
 #!/usr/bin/env python3
-"""P3-3 blackbox replay client (single authorized round).
+"""P3-4 repaired replay client (v2). Copy of p3-3 replay_client.py with the
+defects fixed per P3-4 spec; original files in p3-3-20261115T113800Z untouched.
 
-Streams 2,911 historical GF-dispatched requests to the designated dedicated
-MA endpoint at 1x historical pacing: warmup hour + measurement hour, one
-connection per request, NO retry, inflight budget 64, per-request timeouts
-(connect 15s / first-generated 180s / read-idle 120s / absolute 1800s).
-
-Single asyncio thread; bodies are read from requests.jsonl on demand via
-prebuilt byte offsets. All artifacts under P3_DIR. Credentials ONLY via env
-AIGW_API_KEY; never written to disk.
+Fixes vs v1 (see acceptance_v2.py for the offline test matrix):
+ F1 error-body capture: v1 discarded the body bytes that arrived in the same
+    read as the headers (`rest`) and only re-read once -> 400 bodies appeared
+    empty. v2 reads the full body with framing awareness (Content-Length /
+    chunked / close-delimited), caps at 64 KiB, and tags capture completeness.
+ F2 c2 window: v1 appended failures only; v2 appends every terminal (success
+    or failure), streak-5 and 5-of-last-20 semantics exactly as specified.
+ F3 first-generated deadline (180s) stays active until the first non-empty
+    generated content, independent of bytes/headers/heartbeats received.
+ F4 upload/write/drain waits are bounded by the absolute total deadline.
+ F5 clock/state: run-relative and request-relative times kept separately,
+    terminal_seq per terminal, drain_deadline stored relative (v1 double-
+    subtracted T0 in progress), normal drain no longer mislabeled
+    schedule_window_overrun, empty-group percentiles return null.
+ F6 per-plan-request ledger (sent/not_sent + reason) at run end.
+
+All original protections unchanged: one attempt per record_id, no retry,
+connect 15s / first-gen 180s / read-idle 120s / total 1800s, inflight 64,
+>5s-late stop, 10-miss usage-chain stop, c3 public-error stop, c5 self-limit,
+t0+7200s dispatch window, <=t0+9000s global, post-stop drain <=1800s.
 
-Test mode (P3_TEST_MODE=1) shrinks deadlines and refuses non-loopback hosts;
-used only for offline preflight, never against production.
+Import-safe: nothing executes at import; main() guarded. diag_call.py reuses
+send_request() for the limited online diagnosis (not the scheduler).
 """
 import asyncio, json, os, re, signal, sys, time
 from urllib.parse import urlparse
 
-P3_DIR = os.environ["P3_DIR"]
+P3_DIR = os.environ.get("P3_DIR", "")
 URL = os.environ.get("P3_URL", "[http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions](http://aigateway.huawei.com/d81f49a8-38d4-4926-bc88-0f11b151d689/v1/chat/completions)")
-API_KEY = os.environ["AIGW_API_KEY"]
+API_KEY = os.environ.get("AIGW_API_KEY", "")
 MODEL_TARGET = "DeepSeek-V4-Flash"
 TEST = os.environ.get("P3_TEST_MODE") == "1"
 
-# --- protection constants (client protection rules, NOT SLOs) ---
 T_CONNECT, T_FIRST, T_IDLE, T_TOTAL = 15.0, 180.0, 120.0, 1800.0
 MAX_INFLIGHT, LATE_STOP_S, T_SEND_WINDOW, DRAIN_MAX = 64, 5.0, 7200.0, 1800.0
 FAIL_STREAK, WINDOW_N, WINDOW_FAIL = 5, 20, 5
 STATS_MISS_STOP = 10
+ERR_BODY_CAP = 64 * 1024
 if TEST:
     T_CONNECT, T_FIRST, T_IDLE, T_TOTAL = 2.0, 2.0, 2.0, 8.0
 
@@ -39,33 +52,15 @@
 
 def mono(): return time.monotonic()
 def wall(): return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + (".%03dZ" % (int(time.time() * 1000) % 1000))
-def bj(): return time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.gmtime(time.time() + 8 * 3600))
 
-F_RES = open(os.path.join(P3_DIR, "results.jsonl"), "a", buffering=1)
-F_EVT = open(os.path.join(P3_DIR, "events.jsonl"), "a", buffering=1024 * 1024)
-F_INF = open(os.path.join(P3_DIR, "inflight.jsonl"), "a", buffering=1)
-
-RUN_ID = os.environ.get("P3_RUN_ID", "p3-3-" + time.strftime("%Y%m%dT%H%M%S", time.gmtime()))
-REQFILE = os.path.join(P3_DIR, "data", "requests.jsonl")
-_mem0 = int(open("/proc/meminfo").read().split("MemAvailable:")[1].split("kB")[0]) * 1024
-try: _cg = int(open("/sys/fs/cgroup/memory.max").read())
-except Exception: _cg = 2 ** 62
-MEM_BUDGET = min(4 << 30, 0.25 * min(_mem0, _cg))
-
-def disk_free_b(path):
-    st = os.statvfs(path); return st.f_bavail * st.f_frsize
-def rss():
-    for l in open("/proc/self/status"):
-        if l.startswith("VmRSS:"): return int(l.split()[1]) * 1024
-
-# ---------------------------------------------------------------- stream parser
+# ---------------------------------------------------------------- stream parser (unchanged from v1, verified against P3-2 captures)
 class SSEChunker:
-    """Incremental chunked-transfer decoder + SSE event splitter (bytes->events).
+    """Incremental chunked-transfer decoder + SSE event splitter.
 
     P3-2 wire fact: the final `data: [DONE]` event is terminated by the HTTP
-    chunk boundary (terminal chunk 0), NOT by a trailing blank line — so when
-    the terminal chunk is seen, pending body bytes are flushed as one last
-    event (flush() does the same at EOF as a fallback).
+    chunk boundary (terminal chunk 0), NOT by a trailing blank line — pending
+    body bytes are flushed as one last event when the terminal chunk is seen
+    (flush() does the same at EOF as a fallback).
     """
     def __init__(self):
         self.raw = b""; self.state = 0  # 0=size line, 1=payload, 2=trailing CRLF
@@ -142,7 +137,7 @@
         if c.get("finish_reason"): rec["finish_reason"] = c["finish_reason"]
     if gen: rec["generated"] = gen
     if obj.get("usage") is not None: rec["usage"] = obj["usage"]
-    if obj.get("system_fingerprint"): rec["sysfp"] = obj["system_fingerprint"]
+    if obj.get("system_fingerprint"): rec["system_fingerprint"] = obj["system_fingerprint"]
     if obj.get("id"): rec["resp_id"] = obj["id"]
     if obj.get("model"): rec["resp_model"] = obj["model"]
     if gen: rec["kind"] = "gen"
@@ -151,38 +146,152 @@
     elif rec.get("role"): rec["kind"] = "role"
     return rec
 
+# ---------------------------------------------------------------- error body framing (F1)
+async def read_error_body(reader, first_chunk, hdrs, dl_total):
+    """Read a non-2xx response body with framing awareness.
+
+    Returns dict(kept_b64less_bytes, status, declared_len, framing, read_bytes).
+    status: complete | declared_empty | truncated_over_cap | read_timeout_partial
+            | eof_partial | protocol_anomaly
+    """
+    cap = ERR_BODY_CAP
+    buf = bytearray(first_chunk[:cap])
+    te = "chunked" in (hdrs.get("transfer-encoding") or "").lower()
+    cl_raw = hdrs.get("content-length")
+    declared = int(cl_raw) if cl_raw and cl_raw.isdigit() else None
+    async def rd(limit_s):
+        # one bounded read; None on timeout, b"" on EOF
+        try:
+            return await asyncio.wait_for(reader.read(65536), max(0.001, limit_s))
+        except (asyncio.TimeoutError, TimeoutError):
+            return None
+        except (ConnectionError, OSError):
+            return b""
+    if te:
+        framing = "chunked"
+        # decode chunk framing from buf + stream; kept capped, total tracked separately
+        raw = bytes(buf); kept = bytearray(); total = 0
+        while True:
+            i = raw.find(b"\r\n")
+            if i < 0:
+                data = await rd(min(T_IDLE, dl_total - mono()))
+                if data is None or data == b"":
+                    return {"status": ("read_timeout_partial" if data is None else "eof_partial"),
+                            "kept": bytes(kept), "declared_len": None,
+                            "framing": framing, "read_bytes": total}
+                raw += data; continue
+            try: n = int(raw[:i].split(b";")[0].strip() or b"0", 16)
+            except ValueError:
+                return {"status": "protocol_anomaly", "kept": bytes(kept),
+                        "declared_len": None, "framing": framing, "read_bytes": total}
+            raw = raw[i + 2:]
+            while len(raw) < n + 2:      # payload + CRLF
+                data = await rd(min(T_IDLE, dl_total - mono()))
+                if data is None or data == b"":
+                    return {"status": ("read_timeout_partial" if data is None else "eof_partial"),
+                            "kept": bytes(kept), "declared_len": None,
+                            "framing": framing, "read_bytes": total}
+                raw += data
+            total += n
+            take = min(n, cap - len(kept))
+            if take > 0: kept += raw[:take]
+            raw = raw[n + 2:]
+            if n == 0:
+                break                    # terminal chunk: body complete
+            if mono() > dl_total:
+                return {"status": "read_timeout_partial", "kept": bytes(kept),
+                        "declared_len": None, "framing": framing, "read_bytes": total}
+        st = "complete" if total <= cap else "truncated_over_cap"
+        return {"status": st, "kept": bytes(kept), "declared_len": total,
+                "framing": framing, "read_bytes": total}
+    if declared is not None:
+        framing = "content-length"
+        if declared == 0:
+            return {"status": "declared_empty", "kept": b"", "declared_len": 0,
+                    "framing": framing, "read_bytes": len(buf)}
+        received = len(buf)              # total received toward declared; buf capped at cap
+        while received < declared:
+            data = await rd(min(T_IDLE, dl_total - mono()))
+            if data is None:
+                return {"status": "read_timeout_partial", "kept": bytes(buf),
+                        "declared_len": declared, "framing": framing, "read_bytes": received}
+            if data == b"":
+                return {"status": "eof_partial", "kept": bytes(buf),
+                        "declared_len": declared, "framing": framing, "read_bytes": received}
+            received += len(data)
+            room = cap - len(buf)
+            if room > 0: buf += data[:room]
+        st = "complete" if declared <= cap else "truncated_over_cap"
+        return {"status": st, "kept": bytes(buf), "declared_len": declared,
+                "framing": framing, "read_bytes": received}
+    framing = "close_delimited"
+    received = len(buf)
+    while True:
+        data = await rd(min(T_IDLE, dl_total - mono()))
+        if data is None:
+            return {"status": "read_timeout_partial", "kept": bytes(buf),
+                    "declared_len": None, "framing": framing, "read_bytes": received}
+        if data == b"":
+            break                        # EOF frames the body
+        received += len(data)
+        room = cap - len(buf)
+        if room > 0: buf += data[:room]
+    st = "complete" if received <= cap else "truncated_over_cap"
+    return {"status": st, "kept": bytes(buf), "declared_len": received,
+            "framing": framing, "read_bytes": received}
+
 # ---------------------------------------------------------------- run state
-plan = [json.loads(l) for l in open(os.path.join(P3_DIR, "selected_requests.jsonl"))]
-REQ_FD = open(REQFILE, "rb")
-REG = set()  # live run_one tasks
+REQ_FD = None
+REG = set()
 T0 = None
-S = {"run_id": RUN_ID, "next": 0, "inflight": 0, "max_inflight": 0, "sent": 0,
-     "term_ok": 0, "term_fail": 0, "cancelled": 0, "fail_streak": 0, "last20": [],
-     "stats_miss": 0, "usage_pair_ok": 0, "usage_pair_bad": 0,
-     "truncated_len": 0, "empty_out": 0, "max_dev_ms": 0.0,
-     "stop_new": False, "stop_reason": None, "stop_t": None, "drain_deadline": None}
+S = None
+F_RES = F_EVT = F_INF = None
+
+def new_state(run_id, plan_n):
+    global S
+    S = {"run_id": run_id, "next": 0, "inflight": 0, "max_inflight": 0, "sent": 0,
+         "term_seq": 0, "term_ok": 0, "term_fail": 0, "cancelled": 0,
+         "fail_streak": 0, "last20": [], "stats_miss": 0,
+         "usage_pair_ok": 0, "usage_pair_bad": 0, "truncated_len": 0,
+         "empty_out": 0, "max_dev_ms": 0.0,
+         "stop_new": False, "stop_reason": None, "stop_t": None,
+         "drain_deadline": None, "plan_n": plan_n}
+    return S
+
+def log_evt(record_id, kind, raw, t_req_ms=None):
+    # F5: explicit dual clock bases; never mix
+    F_EVT.write(json.dumps({
+        "t_run_s": round(mono() - T0, 3) if T0 is not None else None,
+        "t_req_ms": round(t_req_ms, 3) if t_req_ms is not None else None,
+        "rid": record_id, "k": kind, "raw": raw}, ensure_ascii=False) + "\n")
 
 def stop_new_requests(reason, evidence):
     if S["stop_new"]: return
     S["stop_new"] = True; S["stop_reason"] = reason; S["stop_t"] = mono() - T0
-    S["drain_deadline"] = min(S["stop_t"] + DRAIN_MAX, T_SEND_WINDOW + DRAIN_MAX)
+    S["drain_deadline"] = min(S["stop_t"] + DRAIN_MAX, T_SEND_WINDOW + DRAIN_MAX)  # RELATIVE seconds (F5)
     snap = {"reason": reason, "evidence": evidence, "t_rel_s": round(S["stop_t"], 3),
-            "wall_utc": wall(), "sent": S["sent"], "not_sent": len(plan) - S["sent"],
+            "wall_utc": wall(), "sent": S["sent"], "not_sent": S["plan_n"] - S["sent"],
             "inflight": S["inflight"]}
     json.dump(snap, open(os.path.join(P3_DIR, "stop_event.json"), "w"), indent=2, ensure_ascii=False)
     log_evt(None, "stop_new", json.dumps(snap, ensure_ascii=False)[:400])
 
-def log_evt(record_id, kind, raw, t_rel=None):
-    F_EVT.write(json.dumps({"t": round(t_rel if t_rel is not None else ((mono() - T0) if T0 else 0), 3),
-                            "rid": record_id, "k": kind, "raw": raw}, ensure_ascii=False) + "\n")
-
 def record_terminal(st):
+    """Single mutual-exclusive terminal submission (F6 guard) + c2/c4 rules (F2)."""
+    if st.get("_recorded"): return
+    st["_recorded"] = True
     status = st.get("status", "transport_error")
+    S["term_seq"] += 1
+    st["terminal_seq"] = S["term_seq"]
+    st["t_terminal_run_s"] = round(mono() - T0, 3)
+    S["inflight"] -= 1                     # decrement BEFORE stop checks: snapshot excludes trigger
+    F_RES.write(json.dumps(st, ensure_ascii=False) + "\n")
     if status == "cancelled":
-        S["cancelled"] += 1
-    elif status == "completed":
-        S["term_ok"] += 1
-        S["fail_streak"] = 0
+        S["cancelled"] += 1                # excluded from streak/window entirely
+        return
+    if status == "completed":
+        S["term_ok"] += 1; S["fail_streak"] = 0      # success resets streak, window kept
+        S["last20"].append(True)
+        if len(S["last20"]) > WINDOW_N: S["last20"].pop(0)
         u = st.get("usage_final") or {}
         pt, ct = u.get("prompt_tokens"), (u.get("prompt_tokens_details") or {}).get("cached_tokens")
         if isinstance(pt, int) and pt > 0 and isinstance(ct, int) and 0 <= ct <= pt:
@@ -198,22 +307,22 @@
         if (S["fail_streak"] >= FAIL_STREAK or
                 (len(S["last20"]) >= WINDOW_N and S["last20"].count(False) >= WINDOW_FAIL)):
             stop_new_requests("c2_fail_streak_or_window",
-                              {"fail_streak": S["fail_streak"], "last20_fails": S["last20"].count(False),
+                              {"fail_streak": S["fail_streak"],
+                               "last20_terminals_fails": S["last20"].count(False),
+                               "last20_len": len(S["last20"]),
                                "last_status": status, "record_id": st.get("record_id")})
     if st.get("finish_reason") == "length": S["truncated_len"] += 1
     if st.get("empty_output"): S["empty_out"] += 1
-    F_RES.write(json.dumps(st, ensure_ascii=False) + "\n")
-    S["inflight"] -= 1
 
 # ---------------------------------------------------------------- per request
 def process_events(st, flow, events, t_disp):
     """Handle parsed SSE events for one request; returns 'done'|'error'|None."""
     for ev in events:
         st["events"] += 1
-        tr = round((mono() - t_disp) * 1000, 2)
+        tr = round((mono() - t_disp) * 1000, 3)
         c = classify_event(ev)
         if c.get("resp_id"): flow["resp_ids"].add(c["resp_id"])
-        if c.get("sysfp"): flow["sysfp"].add(c["sysfp"])
+        if c.get("system_fingerprint"): flow["sysfp"].add(c["system_fingerprint"])
         k = c["kind"]
         if k == "done":
             flow["t_done"] = tr; log_evt(st["record_id"], "done", "[DONE]", tr)
@@ -249,65 +358,75 @@
             log_evt(st["record_id"], k, c.get("raw", "")[:160], tr)
     return None
```
-
-async def run_one(i, rec):
+async def send_request(rec, body, st):
+    """One request over one fresh connection, no retry. Recycles the verified
+    v1 read path with F1/F3/F4 fixes. `body` is the adapted JSON-able dict."""
     t_disp = mono(); t0w = time.time()
-    planned = T0 + rec["offset_s"]
-    dev = t_disp - planned
-    S["max_dev_ms"] = max(S["max_dev_ms"], abs(dev) * 1000)
-    st = {"run_id": RUN_ID, "record_id": rec["record_id"], "hash_id": rec.get("hash_id"),
-          "appid": rec["appid"], "ab": "A" if rec["appid"] == "com.huawei.ucd.uiplus.wa" else "B",
-          "phase": rec["phase"], "idx": i, "planned_offset_s": rec["offset_s"],
-          "planned_send_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t0w + (planned - t_disp))),
-          "t_dispatch_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t0w)),
-          "dispatch_dev_ms": round(dev * 1000, 2), "spec_alias": rec.get("spec_alias"),
-          "decimal_fix_applied": rec.get("decimal_fix_applied"), "source_file": rec.get("source_file"),
-          "csv_line": rec.get("csv_logical_line"), "events": 0, "content_chars": 0,
-          "reasoning_chars": 0, "tool_calls": 0, "conn_mode": "one connection per request, no reuse"}
-    dl_total = t_disp + T_TOTAL; dl_first = t_disp + T_FIRST
+    dl_total = t_disp + T_TOTAL
+    dl_first = t_disp + T_FIRST          # F3: absolute, from actual dispatch
+    st.update({"t_dispatch_wall_utc": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t0w)),
+               "t_dispatch_ts": round(t0w, 3),
+               "timeouts_s": {"connect": T_CONNECT, "first_generated": T_FIRST,
+                              "read_idle": T_IDLE, "total": T_TOTAL}})
+    payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
+    st["req_bytes"] = len(payload)
+    req = (f"POST {PATH} HTTP/1.1\r\nHost: {HOST}\r\nAuthorization: Bearer {API_KEY}\r\n"
+           "Content-Type: application/json\r\nAccept: text/event-stream\r\n"
+           f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n").encode() + payload
     writer = None
     try:
-        REQ_FD.seek(rec["req_offset"]); src_body = json.loads(REQ_FD.read(rec["req_len"]))["request_body"]
-        body = dict(src_body); body["model"] = MODEL_TARGET
-        assert body.get("stream") is True and (body.get("stream_options") or {}).get("include_usage") is True, "adaptation precondition"
-        payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
-        st["req_bytes"] = len(payload); st["src_model"] = src_body.get("model")
-        req = (f"POST {PATH} HTTP/1.1\r\nHost: {HOST}\r\nAuthorization: Bearer {API_KEY}\r\n"
-               "Content-Type: application/json\r\nAccept: text/event-stream\r\n"
-               f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n").encode() + payload
         reader, writer = await asyncio.wait_for(asyncio.open_connection(HOST, PORT), T_CONNECT)
-        writer.write(req); await writer.drain()
+        try:
+            writer.write(req)
+            # F4: upload bounded by absolute total deadline
+            await asyncio.wait_for(writer.drain(), max(0.001, dl_total - mono()))
+        except (asyncio.TimeoutError, TimeoutError):
+            st.update(status="timeout", timeout_kind="total_timeout", detail="upload_stall")
+            raise _Terminal
+        except (ConnectionError, OSError) as e:
+            st.update(status="transport_error", error="write: " + repr(e)[:200]); raise _Terminal
         chunker = SSEChunker()
-        got_byte = False
+        got_byte = False; gen_seen = False
         flow = {"seen_gen": None, "seen_visible": None, "last_gen": None,
                 "t_finish": None, "t_usage": None, "t_done": None,
                 "usage_list": [], "resp_ids": set(), "sysfp": set(), "err_event": None}
         while True:
             now = mono()
-            if now >= dl_total:
-                st.update(status="timeout", timeout_kind="total_timeout"); break
-            rto = (min(T_IDLE, max(0.001, dl_total - now)) if got_byte
-                   else max(0.001, min(dl_total, dl_first) - now))
+            # F3: active deadline set — first-gen absolute stays active until gen_seen
+            deadlines = [dl_total]
+            if not gen_seen:
+                deadlines.append(dl_first)
+            if got_byte:
+                deadlines.append(now + T_IDLE)
+            limit = min(deadlines)
+            if now >= limit:
+                if now >= dl_total:
+                    st.update(status="timeout", timeout_kind="total_timeout")
+                elif not gen_seen and now >= dl_first:
+                    st.update(status="timeout", timeout_kind="first_output_timeout")
+                else:
+                    st.update(status="timeout", timeout_kind="read_idle_timeout")
+                break
             try:
-                data = await asyncio.wait_for(reader.read(65536), rto)
+                data = await asyncio.wait_for(reader.read(65536), limit - now)
             except (asyncio.TimeoutError, TimeoutError):
-                if mono() >= dl_total:
+                now2 = mono()
+                if now2 >= dl_total:
                     st.update(status="timeout", timeout_kind="total_timeout")
+                elif not gen_seen and now2 >= dl_first:
+                    st.update(status="timeout", timeout_kind="first_output_timeout")
                 else:
-                    st.update(status="timeout",
-                              timeout_kind="read_idle_timeout" if got_byte else "first_output_timeout")
+                    st.update(status="timeout", timeout_kind="read_idle_timeout")
                 break
             except (ConnectionError, OSError) as e:
                 st.update(status="transport_error", error="read: " + repr(e)[:200]); break
             if not data:
-                # EOF: flush any pending SSE bytes; [DONE] without blank-line
-                # terminator can only surface here or at terminal-chunk flush
                 process_events(st, flow, chunker.flush(), t_disp)
                 if not st.get("status"):
                     st.update(status="stream_incomplete", error="EOF before [DONE]")
                 break
             if not got_byte:
-                got_byte = True; st["t_first_byte_ms"] = round((mono() - t_disp) * 1000, 2)
+                got_byte = True; st["t_first_byte_ms"] = round((mono() - t_disp) * 1000, 3)
             if "http_status" not in st:
                 st["_hb"] = st.get("_hb", b"") + data
                 head, sep, rest = st["_hb"].partition(b"\r\n\r\n")
@@ -320,24 +439,40 @@
                 hdrs = {}
                 for h in hl[1:]:
                     if ":" in h: k, v = h.split(":", 1); hdrs[k.strip().lower()] = v.strip()
+                st["resp_headers"] = {k: v for k, v in hdrs.items() if k in (
+                    "content-type", "content-length", "transfer-encoding", "connection",
+                    "x-ma-request-id", "x-modelarts-instance-group-id", "x-aigateway-traceid", "x-traceid")}
                 st["x_ma_request_id"] = hdrs.get("x-ma-request-id")
                 st["x_instance_group"] = hdrs.get("x-modelarts-instance-group-id")
                 st["x_gateway_trace"] = hdrs.get("x-aigateway-traceid")
                 if st["http_status"] is None or not (200 <= st["http_status"] < 300):
+                    # F1: framing-aware full error-body capture (rest included)
                     try:
-                        eb = await asyncio.wait_for(reader.read(65536), 5.0)
-                    except Exception: eb = b""
-                    st.update(status="http_error", error_body=eb[:600].decode("utf-8", "replace"))
-                    log_evt(rec["record_id"], "http_error", f"{hl[0]} | {st['error_body'][:200]}", (mono() - t_disp) * 1000)
+                        cap = await read_error_body(reader, rest, hdrs, dl_total)
+                    except Exception as e:
+                        cap = {"status": "protocol_anomaly", "kept": rest[:ERR_BODY_CAP],
+                               "declared_len": None, "framing": "error", "read_bytes": len(rest)}
+                        cap["exc"] = repr(e)[:120]
+                    st.update(status="http_error",
+                              error_body_status=cap["status"],
+                              error_body=cap["kept"].decode("utf-8", "replace"),
+                              error_body_bytes_kept=len(cap["kept"]),
+                              error_body_declared_len=cap["declared_len"],
+                              error_body_framing=cap["framing"])
+                    log_evt(st["record_id"], "http_error",
+                            f"{hl[0]} | capture={cap['status']} kept={len(cap['kept'])} "
+                            f"declared={cap['declared_len']} | {cap['kept'][:200].decode('utf-8','replace')!r}",
+                            round((mono() - t_disp) * 1000, 3))
                     if st["http_status"] in (401, 403):
-                        stop_new_requests("c3_auth_401_403", {"http_status": st["http_status"], "record_id": rec["record_id"]})
+                        stop_new_requests("c3_auth_401_403", {"http_status": st["http_status"], "record_id": st["record_id"]})
                     elif PUBLIC_ERR_RE.search(st.get("error_body", "")) and not CTX_ERR_RE.search(st.get("error_body", "")):
-                        stop_new_requests("c3_public_error", {"http_status": st["http_status"], "body": st["error_body"][:200], "record_id": rec["record_id"]})
+                        stop_new_requests("c3_public_error", {"http_status": st["http_status"], "body": st["error_body"][:200], "record_id": st["record_id"]})
                     break
                 data = rest
                 if not data: continue
-            if process_events(st, flow, chunker.feed(data), t_disp):
-                break
+            r = process_events(st, flow, chunker.feed(data), t_disp)
+            if flow["seen_gen"] is not None: gen_seen = True   # F3 marker
+            if r: break
         if flow["seen_gen"] is not None:
             st["t_first_gen_ms"], st["t_first_gen_type"] = flow["seen_gen"]
         if flow["seen_visible"] is not None: st["t_first_visible_ms"] = flow["seen_visible"]
@@ -351,34 +486,70 @@
         if flow["sysfp"]: st["system_fingerprint"] = sorted(flow["sysfp"])[0]
         if st.get("status") == "completed" and flow["seen_gen"] is None:
             st["empty_output"] = True
-        st["t_close_ms"] = round((mono() - t_disp) * 1000, 2)
+        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
+    except _Terminal:
+        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
     except (asyncio.TimeoutError, TimeoutError):
         st.update(status="transport_error", timeout_kind="connect_timeout", error="connect timeout")
+        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
     except asyncio.CancelledError:
         st.update(status="cancelled", backend_completion="unknown")
+        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
     except (ConnectionError, OSError) as e:
         st.update(status="transport_error", error="connect: " + repr(e)[:200])
+        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
     except Exception as e:
         st.update(status="transport_error", error="client: " + repr(e)[:200])
-        log_evt(rec["record_id"], "client_error", repr(e)[:200])
+        st["t_close_ms"] = round((mono() - t_disp) * 1000, 3)
+        log_evt(st.get("record_id"), "client_error", repr(e)[:200])
     finally:
         if writer:
             try: writer.close()
             except Exception: pass
+        st.pop("_hb", None)
+    return st
+
+class _Terminal(Exception):
+    """internal: jump to common close-out after early terminal state"""
+
+async def run_one(i, rec):
+    t_disp0 = mono()
+    planned = T0 + rec["offset_s"]
+    dev = t_disp0 - planned
+    S["max_dev_ms"] = max(S["max_dev_ms"], abs(dev) * 1000)
+    st = {"run_id": S["run_id"], "record_id": rec["record_id"], "hash_id": rec.get("hash_id"),
+          "appid": rec["appid"], "ab": "A" if rec["appid"] == "com.huawei.ucd.uiplus.wa" else "B",
+          "phase": rec["phase"], "idx": i, "planned_offset_s": rec["offset_s"],
+          "dispatch_dev_ms": round(dev * 1000, 3), "spec_alias": rec.get("spec_alias"),
+          "source_file": rec.get("source_file"), "csv_line": rec.get("csv_logical_line"),
+          "events": 0, "content_chars": 0, "reasoning_chars": 0, "tool_calls": 0,
+          "conn_mode": "one connection per request, no reuse"}
+    try:
+        REQ_FD.seek(rec["req_offset"])
+        src_body = json.loads(REQ_FD.read(rec["req_len"]))["request_body"]
+        body = dict(src_body); body["model"] = MODEL_TARGET
+        assert body.get("stream") is True and (body.get("stream_options") or {}).get("include_usage") is True
+        st["src_model"] = src_body.get("model")
+        await send_request(rec, body, st)
+    except asyncio.CancelledError:
+        st.update(status="cancelled", backend_completion="unknown")
+    except Exception as e:
+        st.update(status="transport_error", error="client: " + repr(e)[:200])
+        log_evt(rec["record_id"], "client_error", repr(e)[:200])
+    finally:
         REG.discard(asyncio.current_task())
         record_terminal(st)
 
 # ---------------------------------------------------------------- scheduler / housekeeping
-async def scheduler():
+async def scheduler(plan):
     global T0
     T0 = mono()
-    json.dump({"run_id": RUN_ID, "t0_wall_utc": wall(), "t0_wall_beijing": bj(),
-               "t0_mono": T0, "url": URL, "endpoint": f"{HOST}:{PORT}", "plan_n": len(plan),
-               "mem_budget_bytes": MEM_BUDGET, "mem_avail_at_start": _mem0, "cgroup_max": _cg,
-               "timeouts_s": {"connect": T_CONNECT, "first_generated": T_FIRST, "read_idle": T_IDLE, "total": T_TOTAL},
+    json.dump({"run_id": S["run_id"], "t0_wall_utc": wall(), "t0_mono": T0, "url": URL,
+               "endpoint": f"{HOST}:{PORT}", "plan_n": len(plan),
+               "timeouts_s": {"connect": T_CONNECT, "first_generated": T_FIRST,
+                              "read_idle": T_IDLE, "total": T_TOTAL},
                "max_inflight": MAX_INFLIGHT, "late_stop_s": LATE_STOP_S,
-               "client": "python3 asyncio raw-socket, single thread",
-               "cpu_cores_visible": os.cpu_count()},
+               "client": "python3 asyncio raw-socket v2, single thread"},
               open(os.path.join(P3_DIR, "run_start.json"), "w"), indent=2, ensure_ascii=False)
     log_evt(None, "t0", wall())
     while S["next"] < len(plan) and not S["stop_new"]:
@@ -395,57 +566,98 @@
         await asyncio.sleep(0)
     log_evt(None, "scheduler_exit", json.dumps({"sent": S["sent"], "next": S["next"], "stop": S["stop_reason"]})[:200])
 
-async def housekeeping():
+def write_ledger(plan):
+    """F6: per planned record — sent+terminal or not_sent+reason."""
+    got = {}
+    try:
+        for l in open(os.path.join(P3_DIR, "results.jsonl")):
+            r = json.loads(l); got[r["record_id"]] = r
+    except FileNotFoundError:
+        pass
+    with open(os.path.join(P3_DIR, "plan_ledger.jsonl"), "w") as f:
+        for rec in plan:
+            r = got.get(rec["record_id"])
+            f.write(json.dumps({
+                "record_id": rec["record_id"], "appid": rec["appid"], "phase": rec["phase"],
+                "planned_offset_s": rec["offset_s"],
+                "sent": r is not None,
+                "terminal_status": (r or {}).get("status"),
+                "not_sent_reason": None if r is not None else (S["stop_reason"] or "schedule_not_reached"),
+            }, ensure_ascii=False) + "\n")
+
+async def housekeeping(plan):
     stop_path = os.path.join(P3_DIR, "STOP")
     while True:
         await asyncio.sleep(2 if TEST else 10)
         try:
+            _mem0 = int(open("/proc/meminfo").read().split("MemAvailable:")[1].split("kB")[0]) * 1024
+            def _disk(): stv = os.statvfs(P3_DIR); return stv.f_bavail * stv.f_frsize
+            def _rss():
+                for l in open("/proc/self/status"):
+                    if l.startswith("VmRSS:"): return int(l.split()[1]) * 1024
             if not S["stop_new"] and os.path.exists(stop_path):
                 stop_new_requests("c6_user_stop", {"via": "STOP sentinel file"})
-            if not S["stop_new"] and disk_free_b(P3_DIR) < (1 << 30):
-                stop_new_requests("c5_disk_lt_1gib", {"free_bytes": disk_free_b(P3_DIR)})
-            if not S["stop_new"] and rss() > MEM_BUDGET:
-                stop_new_requests("c5_mem_budget", {"rss": rss(), "budget": MEM_BUDGET})
-            if S["stop_new"] and S["drain_deadline"] is not None and mono() - T0 >= S["drain_deadline"] and S["inflight"] > 0:
+            if not S["stop_new"] and _disk() < (1 << 30):
+                stop_new_requests("c5_disk_lt_1gib", {"free_bytes": _disk()})
+            if not S["stop_new"] and _rss() > S.get("mem_budget", 4 << 30):
+                stop_new_requests("c5_mem_budget", {"rss": _rss(), "budget": S.get("mem_budget")})
+            if (S["stop_new"] and S["drain_deadline"] is not None
+                    and mono() - T0 >= S["drain_deadline"] and S["inflight"] > 0):
                 for t in list(REG): t.cancel()
                 await asyncio.sleep(0.2)
-            if not S["stop_new"] and mono() - T0 > T_SEND_WINDOW + 60:
+            # F5: overrun label only when dispatch is genuinely behind (not normal drain)
+            if (not S["stop_new"] and S["next"] < len(plan)
+                    and mono() - T0 > T_SEND_WINDOW + 60):
                 stop_new_requests("schedule_window_overrun", {"t_rel_s": round(mono() - T0, 1)})
+            prog = {"t_rel_s": round(mono() - T0, 1), "wall_utc": wall(),
+                    "sent": S["sent"], "next_plan_idx": S["next"], "plan_total": len(plan),
+                    "terminals": S["term_seq"], "completed_ok": S["term_ok"], "failed": S["term_fail"],
+                    "cancelled": S["cancelled"], "inflight": S["inflight"], "max_inflight": S["max_inflight"],
+                    "max_dispatch_dev_ms": round(S["max_dev_ms"], 3),
+                    "usage_pair_ok": S["usage_pair_ok"], "usage_pair_bad": S["usage_pair_bad"],
+                    "fail_streak": S["fail_streak"], "last20_fails": S["last20"].count(False),
+                    "stop": ({"reason": S["stop_reason"], "t_rel_s": S["stop_t"]} if S["stop_new"] else None),
+                    "drain_deadline_rel_s": (round(S["drain_deadline"], 1) if S["drain_deadline"] is not None
+                                             else round(T_SEND_WINDOW + DRAIN_MAX, 1))}  # F5: already relative
+            tmp = os.path.join(P3_DIR, "progress.json.tmp")
+            with open(tmp, "w") as f: json.dump(prog, f)
+            os.replace(tmp, os.path.join(P3_DIR, "progress.json"))
+            F_INF.write(json.dumps(prog) + "\n")
+            if (S["stop_new"] or S["next"] >= len(plan)) and S["inflight"] == 0:
+                break
         except Exception as e:
             if not S["stop_new"]:
                 stop_new_requests("c5_housekeeping", {"err": repr(e)[:200]})
-        prog = {"t_rel_s": round(mono() - T0, 1), "wall_utc": wall(), "wall_beijing": bj(),
-                "phase_now": ("warmup" if mono() - T0 < 3600 else ("measurement" if mono() - T0 < 7200 else "drain")),
-                "sent": S["sent"], "next_plan_idx": S["next"], "plan_total": len(plan),
-                "completed_ok": S["term_ok"], "failed": S["term_fail"], "cancelled": S["cancelled"],
-                "inflight": S["inflight"], "max_inflight": S["max_inflight"],
-                "max_dispatch_dev_ms": round(S["max_dev_ms"], 1),
-                "usage_pair_ok": S["usage_pair_ok"], "usage_pair_bad": S["usage_pair_bad"],
-                "rss_mb": round(rss() / 1048576, 1), "disk_free_gib": round(disk_free_b(P3_DIR) / 2**30, 1),
-                "stop": ({"reason": S["stop_reason"], "t_rel_s": S["stop_t"]} if S["stop_new"] else None),
-                "drain_deadline_rel_s": round((S["drain_deadline"] - T0) if S["drain_deadline"] else (T_SEND_WINDOW + DRAIN_MAX), 1)}
-        tmp = os.path.join(P3_DIR, "progress.json.tmp")
-        with open(tmp, "w") as f: json.dump(prog, f)
-        os.replace(tmp, os.path.join(P3_DIR, "progress.json"))
-        F_INF.write(json.dumps(prog) + "\n")
-        if ((S["stop_new"] or S["next"] >= len(plan)) and S["inflight"] == 0):
-            break
-    fin = {k: v for k, v in S.items() if k not in ("last20",)}
+    fin = {k: v for k, v in S.items() if k != "last20"}
     fin["t_end_rel_s"] = round(mono() - T0, 1); fin["t_end_wall_utc"] = wall()
     json.dump(fin, open(os.path.join(P3_DIR, "run_final_state.json"), "w"), indent=2, ensure_ascii=False)
+    write_ledger(plan)
     F_RES.flush(); F_EVT.flush(); F_INF.flush()
 
 async def main():
+    global F_RES, F_EVT, F_INF, REQ_FD
+    plan = [json.loads(l) for l in open(os.path.join(P3_DIR, "selected_requests.jsonl"))]
+    run_id = os.environ.get("P3_RUN_ID", "p3-4-" + time.strftime("%Y%m%dT%H%M%S", time.gmtime()))
+    new_state(run_id, len(plan))
+    _mem0 = int(open("/proc/meminfo").read().split("MemAvailable:")[1].split("kB")[0]) * 1024
+    try: _cg = int(open("/sys/fs/cgroup/memory.max").read())
+    except Exception: _cg = 2 ** 62
+    S["mem_budget"] = min(4 << 30, 0.25 * min(_mem0, _cg))
+    F_RES = open(os.path.join(P3_DIR, "results.jsonl"), "a", buffering=1)
+    F_EVT = open(os.path.join(P3_DIR, "events.jsonl"), "a", buffering=1024 * 1024)
+    F_INF = open(os.path.join(P3_DIR, "inflight.jsonl"), "a", buffering=1)
+    REQ_FD = open(os.path.join(P3_DIR, "data", "requests.jsonl"), "rb")
     for sig in (signal.SIGTERM, signal.SIGINT):
         try: asyncio.get_running_loop().add_signal_handler(
             sig, lambda: stop_new_requests("c6_user_stop", {"via": "signal"}))
         except Exception: pass
-    h = asyncio.create_task(housekeeping())
-    await scheduler()
+    h = asyncio.create_task(housekeeping(plan))
+    await scheduler(plan)
     if REG:
         await asyncio.gather(*list(REG), return_exceptions=True)
     if not h.done():
         await asyncio.gather(h, return_exceptions=True)
 
 if __name__ == "__main__":
+    if not P3_DIR: sys.exit("P3_DIR required")
     asyncio.run(main())
```


#### `reverify_p3_3.py`

```python
#!/usr/bin/env python3
"""P3-4 §5.1: offline re-verification of the P3-3 round-1 artifacts.

Import-safe (no network, no side effects beyond writing reverify_out.json in
this directory). Reconstructs dispatch/terminal run-relative times from
results.jsonl fields (planned_offset_s + dispatch_dev_ms + t_close_ms), never
from the mixed-basis events.jsonl timestamps.
"""
import json, os, hashlib

P3 = "/mnt/esfs/zhangxiyue/DSK_11.15/artifacts/maas_pilot/p3-3-20261115T113800Z"
HERE = os.path.dirname(os.path.abspath(__file__))

def load(name):
    return [json.loads(l) for l in open(os.path.join(P3, name))]

rows = load("results.jsonl")                       # terminal order (append at terminal)
plan = {r["record_id"]: r for r in load("selected_requests.jsonl")}
fin = json.load(open(os.path.join(P3, "run_final_state.json")))
stop = json.load(open(os.path.join(P3, "stop_event.json")))

out = {}

# ---- 1. accounting ------------------------------------------------------------
from collections import Counter
st = Counter(r["status"] for r in rows)
out["accounting"] = {
    "plan_total": len(plan), "sent_rows": len(rows),
    "not_sent": len(plan) - len(rows),
    "terminals": dict(st),
    "unique_record_ids": len({r["record_id"] for r in rows}) == len(rows),
    "all_rows_in_plan": all(r["record_id"] in plan for r in rows),
    "sent_plan_idx_contiguous_0_to_153": sorted(r["idx"] for r in rows) == list(range(len(rows))),
    "ab_split": {"%s_%s" % (ab, s): n for (ab, s), n in
                 sorted(Counter((r["ab"], r["status"]) for r in rows).items())},
    "phase_all_warmup": all(r["phase"] == "warmup" for r in rows),
}

# ---- 2. run-relative dispatch/terminal times ----------------------------------
# dispatch_runrel = planned_offset + dispatch_dev/1000  (dev signed: actual-planned)
# terminal_runrel = dispatch_runrel + t_close_ms/1000
for r in rows:
    r["_disp"] = plan[r["record_id"]]["offset_s"] + r["dispatch_dev_ms"] / 1000.0
    r["_term"] = r["_disp"] + r["t_close_ms"] / 1000.0
rows_t = sorted(rows, key=lambda r: r["_term"])     # verify file order == terminal order
out["file_order_is_terminal_order"] = [r["record_id"] for r in rows] == [r["record_id"] for r in rows_t]

fails = [i for i, r in enumerate(rows) if r["status"] != "completed"]   # 0-based terminal idx
out["failure_terminal_indices_0based"] = fails

# ---- 3. as-implemented stop (from code semantics + logs) ----------------------
# v1 c2: last20 list appended ONLY on failure; stop when len(last20)>=20 and
# count>=5 -> triggers exactly at the 20th failure terminal. stop_event.json
# confirms trigger record L1809 == rows[151]? verify by record_id.
trig_idx = fails[19] if len(fails) >= 20 else None
trig = rows[trig_idx] if trig_idx is not None else {}
at_trig = {
    "trigger_record_id": trig.get("record_id"),
    "trigger_is_L1809": trig.get("record_id") == "p3-1-5600c009ee10505d-L1809",
    "terminal_seq_1based": trig_idx + 1 if trig_idx is not None else None,
    "terminals_so_far_incl_trigger": trig_idx + 1,
    "completed_so_far": sum(1 for r in rows[:trig_idx + 1] if r["status"] == "completed"),
    "failed_so_far": 20,
    # sent at the trigger terminal time = rows dispatched with _disp <= trigger _term
    "sent_at_trigger_time": sum(1 for r in rows if r["_disp"] <= trig["_term"]) if trig else None,
    "inflight_excl_trigger(stop_event=11)": stop["inflight"],
    "stop_t_rel_s(stop_event)": stop["t_rel_s"],
    "trigger_terminal_time_runrel_s": round(trig["_term"], 3) if trig else None,
    "note": "stop_event inflight=11 INCLUDES the triggering request (v1 decrements after check)",
}
out["as_implemented_stop"] = at_trig

# ---- 4. post-stop drain composition -------------------------------------------
after = rows[trig_idx + 1:]
out["post_stop_drain"] = {
    "terminals_after_trigger": len(after),
    "statuses_after_trigger": dict(Counter(r["status"] for r in after)),
    "inflight_recheck": {"stop_event_says": 11, "excl_trigger": 10,
                          "after_drain_terminals": len(after)},
    "v1_report_claimed_10_completed_plus_1_400": None,  # filled below
}
out["post_stop_drain"]["v1_report_claimed_10_completed_plus_1_400"] = (
    "WRONG: all %d post-trigger terminals are completed; the '1 x 400' was the "
    "trigger itself, still counted in inflight at stop" % len(after)
    if all(r["status"] == "completed" for r in after) else "PARTIAL")

# ---- 5. corrected c2 offline replay (5 failures among last 20 terminals) -------
spec_idx = next((i for i in range(len(rows)) if i >= 19 and
                 sum(1 for r in rows[i - 19:i + 1] if r["status"] != "completed") >= 5), None)
if spec_idx is not None:
    t_spec = rows[spec_idx]["_term"]
    out["as_specified_c2"] = {
        "trigger_terminal_1based": spec_idx + 1,
        "trigger_record_id": rows[spec_idx]["record_id"],
        "failures_in_first_window": sum(1 for r in rows[:spec_idx + 1] if r["status"] != "completed"),
        "sent_at_specified_trigger_time": sum(1 for r in rows if r["_disp"] <= t_spec),
        "trigger_time_runrel_s": round(t_spec, 3),
        "not_sent_if_stopped_then": len(plan) - sum(1 for r in rows if r["_disp"] <= t_spec),
        "extra_sent_by_v1_bug_lower_bound": len(rows) - sum(1 for r in rows if r["_disp"] <= t_spec),
        "extra_sent_exact": None,
        "extra_note": "exact extra = dispatched in (t_spec, t_stop_v1] window; requests dispatched "
                      "before t_spec would have terminated/been collected under the correct rule; "
                      "lower bound counts only dispatches after t_spec",
    }
    out["as_specified_c2"]["extra_sent_exact"] = sum(
        1 for r in rows if t_spec < r["_disp"] <= at_trig["trigger_terminal_time_runrel_s"])

# consecutive-5 check under both readings
consec = next((i for i in range(4, len(rows)) if all(rows[j]["status"] != "completed" for j in range(i - 4, i + 1))), None)
out["five_consecutive_failures_ever"] = (consec + 1) if consec is not None else "never"

# ---- 6. old-report claims vs recomputed ----------------------------------------
out["v1_report_errata"] = {
    "claim_stop_at_154th_terminal(written as 'sent154')": {
        "verdict": "WRONG", "actual": "stop at terminal #%d (20th failure); analyze_p3_3.py "
        "as_implemented_stop_terminal=sent was a bug" % (trig_idx + 1)},
    "claim_extra_134_sent": {
        "verdict": "NOT_SUPPORTED", "actual": "154-minus-terminal-20 is not the extra count; "
        "recomputed: extra dispatches in (t_spec, t_v1stop] = %s; plus at-stop in-flight "
        "would still have been collected" % out.get("as_specified_c2", {}).get("extra_sent_exact")},
    "claim_post_stop_10_completed_plus_1_400": {
        "verdict": "WRONG", "actual": out["post_stop_drain"]["v1_report_claimed_10_completed_plus_1_400"]},
    "claim_first3_terminals_400": {
        "verdict": "verified", "actual": [rows[i]["status"] for i in range(3)] == ["http_error"] * 3},
    "dispatch_dev_max_ms_recomputed": round(max(abs(r["dispatch_dev_ms"]) for r in rows), 3),
    "max_inflight_recomputed": None,
}
# max inflight recompute: count alive intervals
events = []
for r in rows:
    events.append((r["_disp"], 1)); events.append((r["_term"], -1))
events.sort()
cur = mx = 0
for _, d in events:
    cur += d; mx = max(mx, cur)
out["v1_report_errata"]["max_inflight_recomputed"] = mx  # lower bound: misses unfinished at cutoff (0 here)

# progress.json last snapshot cross-check
prog = json.load(open(os.path.join(P3, "progress.json")))
out["progress_final_snapshot"] = {k: prog[k] for k in
    ("t_rel_s", "sent", "completed_ok", "failed", "inflight", "stop")}
out["run_final_state_crosscheck"] = {
    "fin.sent==len(rows)": fin["sent"] == len(rows),
    "fin.term_ok==completed": fin["term_ok"] == st.get("completed", 0),
    "fin.term_fail==failed": fin["term_fail"] == st.get("http_error", 0),
}

json.dump(out, open(os.path.join(HERE, "reverify_out.json"), "w"), indent=1, ensure_ascii=False)
print(json.dumps(out, indent=1, ensure_ascii=False))
```


#### `acceptance_v2.py`

```python
#!/usr/bin/env python3.13
"""P3-4 §4 offline acceptance for replay_client_v2 — loopback only, TEST mode
(shrunk timeouts: connect/first-gen/idle 2s, total 8s), no real MA calls ever.

Runs replay_client_v2's real main() per case against scripted fake servers in
fresh scratch dirs, then prints PASS/FAIL and writes acceptance_out.json.

Matrix (spec §4.1/§4.2):
  error body: same-write CL / split CL / chunked / CL:0 / partial-then-stall /
              over-64KiB truncation / close-delimited
  c2 window : 19-not-full / 20-with-5-scattered / success-slides-failure-out /
              5-consecutive / streak-reset-by-success
  deadlines : heartbeat-only -> first_output despite idle resets / upload stall
              -> total / headers-then-silent -> first_output / mid-idle /
              drip-past-total -> total (not idle) / stream reset / EOF no DONE
  lifecycle : finish->usage->DONE ordering / usage missing / drain-cancel
              excludes cancelled from window / no overrun label on normal end /
              terminal_seq unique / plan ledger sent+not_sent
Not simulatable on loopback (documented, branch reviewed only): true TCP
connect black-hole timeout; c5 disk/mem trips (paths kept identical to v1).
"""
import asyncio, json, os, shutil, socket, sys, time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
RESULTS = {}

# ---------------------------------------------------------------- case table --
# ("name", n_records, outcome_seq, patch dict)
# outcome letters per record (server behavior in terminal/dispatch order):
#   o normal SSE success   n success without usage   e EOF without DONE
#   f 500 headers+body one write      F 400 headers then body after 0.4s
#   c chunked error body   z CL:0 error   p partial body then stall
#   b 200KB error body     d close-delimited error
#   h heartbeat forever    H headers then silence   u never reads (upload stall)
#   r mid-stream RST       m gen then idle          w drips past total
#   s stall 30s (no read)  x SSE public api_error   L late-occupier
# serialized c2 cases: MAX_INFLIGHT=1 + 0.6s spacing (> response time) so
# terminal order == plan order and the window/streak rules are exercised
# deterministically instead of racing on response latencies.
SER = {"MAX_INFLIGHT": 1}
CASES = [
    ("err_cl_same_write",    1, "f", {}),
    ("err_cl_split",         1, "F", {}),
    ("err_chunked",          1, "c", {}),
    ("err_cl_zero",          1, "z", {}),
    ("err_partial_timeout",  1, "p", {}),
    ("err_over_cap",         1, "b", {}),
    ("err_close_delim",      1, "d", {}),
    ("c2_19_no_window",     19, "fff" + "o" * 16, SER),                   # 3 fails, window never full
    ("c2_20_scattered",     20, "oooo" + "f" + "ooo" + "f" + "ooo" + "f" + "ooo" + "f" + "oo" + "f", SER),  # fails idx 4,8,12,16,19: 5th fail == terminal 20 -> WINDOW rule
    ("c2_slide_out",        24, "ffff" + "o" * 20, SER),                  # 4 early fails slide out
    ("c2_streak",           10, "ooo" + "fffff" + "oo", SER),             # 5 consecutive -> stop @terminal 8
    ("c2_streak_reset",     10, "ffffoffffo", SER),                       # streak never reaches 5
    ("heartbeat_only",       1, "h", {}),
    ("headers_silent",       1, "H", {}),
    ("upload_stall",         1, "u", {}),
    ("conn_reset",           1, "r", {}),
    ("mid_idle",             1, "m", {}),
    ("drip_total",           1, "w", {}),
    ("normal",               1, "o", {}),
    ("usage_missing",        1, "n", {}),
    ("eof_no_done",          1, "e", {}),
    ("c3_then_drain_cancel", 2, "sx", {"DRAIN_MAX": 3.0, "T_FIRST": 30.0, "T_TOTAL": 30.0}),
    ("lifecycle",            3, "ooo", {}),
    ("c1_cap",               2, "so", {"MAX_INFLIGHT": 1, "DRAIN_MAX": 3.0}),
    ("c1_late",              2, "oo", {"LATE_STOP_S": -1.0}),             # late branch, sent=0
]
SPACING = {"c2_19_no_window": 0.6, "c2_20_scattered": 0.6, "c2_slide_out": 0.6,
           "c2_streak": 0.6, "c2_streak_reset": 0.6}

# ---------------------------------------------------------------- fakes --------
def chunk(b): return hex(len(b))[2:].encode() + b"\r\n" + b + b"\r\n"
def sse(o):
    p = o if isinstance(o, str) else json.dumps(o, ensure_ascii=False)
    return f"data: {p}\n\n".encode()
EVS = {
    "role": {"id": "chatcmpl-t", "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]},
    "g1": {"id": "chatcmpl-t", "choices": [{"index": 0, "delta": {"content": "第一段"}, "finish_reason": None}]},
    "g2": {"id": "chatcmpl-t", "choices": [{"index": 0, "delta": {"content": "second🚀"}, "finish_reason": None}]},
    "finish": {"id": "chatcmpl-t", "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
    "usage": {"id": "chatcmpl-t", "choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20,
              "total_tokens": 120, "prompt_tokens_details": {"cached_tokens": 40}, "ttft": 123, "tpot": 7}},
}
HDRS = ("HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nTransfer-Encoding: chunked\r\n"
        "X-Ma-Request-Id: ma-req-t-1\r\nX-Modelarts-Instance-Group-Id: cdffa000-828f-4092-b0ae-14221bfacd4d\r\n"
        "X-AIGateway-TraceId: tr-t\r\n\r\n").encode()
ERRJSON = json.dumps({"error": {"message": "administrator limit: expected request prompt tokens + "
        "output tokens <= 131072, but you sent 160000", "code": 400}}, ensure_ascii=False).encode()

async def read_req(reader):
    hdr = await reader.readuntil(b"\r\n\r\n")
    n = int([l for l in hdr.decode().split("\r\n") if l.lower().startswith("content-length")][0].split(":")[1])
    body = b""
    while len(body) < n: body += await reader.readexactly(n - len(body))
    return hdr, body

async def serve_normal(w, include_usage=True):
    w.write(HDRS); await w.drain()
    out = b": keep-alive comment\n\n" + sse(EVS["role"]) + sse(EVS["g1"])
    w.write(chunk(out)); await w.drain()
    await asyncio.sleep(0.15)
    half = f'data: {json.dumps(EVS["g2"], ensure_ascii=False)[:20]}'.encode()
    w.write(chunk(half)); await w.drain()
    await asyncio.sleep(0.15)
    rest = (f'{json.dumps(EVS["g2"], ensure_ascii=False)[20:]}\n\n').encode()
    tail = sse(EVS["finish"]) + (sse(EVS["usage"]) if include_usage else b"")
    w.write(chunk(rest + tail)); await w.drain()
    w.write(b"d\r\ndata: [DONE]\n\r\n0\r\n\r\n"); await w.drain()

async def handler(reader, writer, name, seq, counter):
    i = counter[0]; counter[0] += 1
    o = seq[i] if i < len(seq) else "o"
    try:
        if o == "u":                       # upload stall: accept, never read
            await asyncio.sleep(30.0); return
        await read_req(reader)
        if o in ("o", "L"):
            if o == "L": await asyncio.sleep(6.5)   # occupy the single inflight slot -> next late
            await serve_normal(writer)
        elif o == "n": await serve_normal(writer, include_usage=False)
        elif o == "f":                     # 500, headers+body one write, CL framing
            writer.write(b"HTTP/1.1 500 Internal Server Error\r\nContent-Length: %d\r\n\r\n" % len(ERRJSON) + ERRJSON)
            await writer.drain()
        elif o == "F":                     # split: headers, pause, body
            writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: %d\r\n\r\n" % len(ERRJSON)); await writer.drain()
            await asyncio.sleep(0.4)
            writer.write(ERRJSON); await writer.drain()
        elif o == "c":                     # chunked error body
            writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n")
            await writer.drain()
            writer.write(chunk(ERRJSON[:60]) + chunk(ERRJSON[60:]) + b"0\r\n\r\n"); await writer.drain()
        elif o == "z":
            writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n"); await writer.drain()
        elif o == "p":                     # partial then stall
            writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 1000\r\n\r\n" + b"x" * 40); await writer.drain()
            await asyncio.sleep(30.0)
        elif o == "b":                     # over-cap body, fully sent
            blob = (b'{"error":{"message":"' + b"z" * 204772 + b'"}}')
            writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: %d\r\n\r\n" % len(blob) + blob)
            await writer.drain()
        elif o == "d":                     # close-delimited (no CL, no TE)
            writer.write(b"HTTP/1.1 503 Service Unavailable\r\nContent-Type: text/plain\r\n\r\n" + b"upstream gone")
            await writer.drain(); writer.close(); await writer.wait_closed(); return
        elif o == "h":                     # heartbeat forever, no generation
            writer.write(HDRS); await writer.drain()
            for _ in range(100):
                await asyncio.sleep(0.3)
                writer.write(chunk(b": ping\n\n")); await writer.drain()
        elif o == "H":                     # headers then silence
            writer.write(HDRS); await writer.drain(); await asyncio.sleep(30.0)
        elif o == "r":                     # stream reset mid-generation (true RST)
            writer.write(HDRS); await writer.drain()
            writer.write(chunk(sse(EVS["role"]) + sse(EVS["g1"]))); await writer.drain()
            await asyncio.sleep(0.2)
            import struct
            sck = writer.get_extra_info("socket")
            sck.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            writer.close(); await writer.wait_closed(); return
        elif o == "m":                     # gen then idle > 2s
            writer.write(HDRS); await writer.drain()
            writer.write(chunk(sse(EVS["role"]) + sse(EVS["g1"]))); await writer.drain()
            await asyncio.sleep(5.0)
        elif o == "w":                     # content drips past total (8s)
            writer.write(HDRS); await writer.drain()
            writer.write(chunk(sse(EVS["role"]))); await writer.drain()
            for _ in range(14):
                await asyncio.sleep(1.0)
                writer.write(chunk(sse(EVS["g1"]))); await writer.drain()
        elif o == "e":                     # EOF without DONE
            writer.write(HDRS); await writer.drain()
            writer.write(chunk(sse(EVS["role"]) + sse(EVS["g1"]))); await writer.drain()
            await asyncio.sleep(0.3)
        elif o == "s":                     # c3 case: first conn stalls, no read issue
            await asyncio.sleep(30.0)
        elif o == "x":                     # public api_error in SSE
            writer.write(HDRS); await writer.drain()
            writer.write(chunk(sse({"error": {"message": "model not exist", "code": 404}}))); await writer.drain()
            await asyncio.sleep(0.2)
    except Exception:
        pass
    finally:
        try: writer.close()
        except Exception: pass

# ---------------------------------------------------------------- per-case run -
def build_scratch(case, n, seq):
    d = os.path.join(ROOT, "_acceptance", case)
    shutil.rmtree(d, ignore_errors=True); os.makedirs(os.path.join(d, "data"))
    sp = SPACING.get(case, 0.05)
    plan, bodies = [], []
    for i in range(n):
        body = {"model": "DeepSeek-V4-Flash-0731",
                "messages": [{"role": "user", "content": "大" * (2 << 21) if seq[i] == "u" else "历史正文" * 50}],
                "stream": True, "stream_options": {"include_usage": True}}
        plan.append({"record_id": f"rec-{case}-{i:03d}", "hash_id": f"h{i:03d}",
                     "appid": "com.huawei.ucd.uiplus.wa", "phase": "warmup",
                     "offset_s": round(0.05 + i * sp, 3), "csv_logical_line": i + 1,
                     "source_file": "synthetic", "spec_alias": "128K", "req_offset": 0, "req_len": 0})
        bodies.append(body)
    blob = b""; offs = []
    for b in bodies:
        offs.append((len(blob), len(json.dumps({"request_body": b}, ensure_ascii=False).encode()) + 1))
        blob += json.dumps({"request_body": b}, ensure_ascii=False).encode() + b"\n"
    open(os.path.join(d, "data", "requests.jsonl"), "wb").write(blob)
    for i, p in enumerate(plan):
        p["req_offset"], p["req_len"] = offs[i]
    with open(os.path.join(d, "selected_requests.jsonl"), "w") as f:
        for p in plan: f.write(json.dumps(p, ensure_ascii=False) + "\n")
    return d

async def run_case(rc, name, n, seq, patch):
    d = build_scratch(name, n, seq)
    counter = [0]
    srv = await asyncio.start_server(lambda r, w: handler(r, w, name, seq, counter), "127.0.0.1", 0)
    port = srv.sockets[0].getsockname()[1]
    saved = {k: getattr(rc, k) for k in patch}          # restore defaults after case
    for k, v in patch.items(): setattr(rc, k, v)
    rc.P3_DIR = d
    rc.HOST, rc.PORT, rc.PATH = "127.0.0.1", port, "/v1/chat/completions"
    t = time.monotonic()
    try:
        await rc.main()
    except Exception as e:
        RESULTS[name] = {"error": repr(e)}
    finally:
        for k, v in saved.items(): setattr(rc, k, v)
    dur = time.monotonic() - t
    if srv: srv.close()
    rows = [json.loads(l) for l in open(os.path.join(d, "results.jsonl"))] \
        if os.path.exists(os.path.join(d, "results.jsonl")) else []
    out = {"duration_s": round(dur, 2),
           "statuses": [r.get("status") for r in rows],
           "terminal_seq": [r.get("terminal_seq") for r in rows],
           "timeout_kinds": [r.get("timeout_kind") for r in rows if r.get("timeout_kind")],
           "err": [{k: r.get(k) for k in ("http_status", "error_body_status", "error_body_bytes_kept",
                                          "error_body_declared_len", "error_body_framing", "detail")}
                   for r in rows if r.get("status") == "http_error"],
           "err_body_head": next((r.get("error_body", "")[:100] for r in rows
                                  if r.get("status") == "http_error"), None)}
    for p in ("stop_event.json", "run_final_state.json", "progress.json"):
        fp = os.path.join(d, p)
        if os.path.exists(fp):
            out[p.replace(".json", "")] = json.load(open(fp))
    led = os.path.join(d, "plan_ledger.jsonl")
    if os.path.exists(led):
        lg = [json.loads(l) for l in open(led)]
        out["ledger"] = {"n": len(lg), "sent_true": sum(1 for x in lg if x["sent"]),
                         "not_sent": [x["not_sent_reason"] for x in lg if not x["sent"]]}
    if rows:
        r0 = rows[0]
        out["r0"] = {k: r0.get(k) for k in ("t_first_gen_ms", "t_first_gen_type", "t_usage_ms",
                                            "t_done_ms", "usage_final", "finish_reason",
                                            "error", "detail")}
    RESULTS[name] = out
    return out

# ---------------------------------------------------------------- verdicts -----
def verdicts():
    V = []
    def add(name, ok, note): V.append({"case": name, "pass": bool(ok), "note": note})
    r = RESULTS
    def g(n): return r.get(n, {})
    e = g("err_cl_same_write"); add("err_cl_same_write",
        e.get("statuses") == ["http_error"] and e["err"][0]["error_body_status"] == "complete"
        and e["err"][0]["error_body_bytes_kept"] == len(ERRJSON)
        and "administrator limit" in (e.get("err_body_head") or ""),
        f"capture={e.get('err', [{}])[0].get('error_body_status')} kept={e.get('err', [{}])[0].get('error_body_bytes_kept')}")
    e = g("err_cl_split"); add("err_cl_split",
        e.get("statuses") == ["http_error"] and e["err"][0]["error_body_status"] == "complete"
        and e["err"][0]["error_body_bytes_kept"] == len(ERRJSON), str(e.get("err")))
    e = g("err_chunked"); add("err_chunked",
        e.get("statuses") == ["http_error"] and e["err"][0]["error_body_status"] == "complete"
        and e["err"][0]["error_body_framing"] == "chunked"
        and e["err"][0]["error_body_bytes_kept"] == len(ERRJSON), str(e.get("err")))
    e = g("err_cl_zero"); add("err_cl_zero",
        e.get("statuses") == ["http_error"] and e["err"][0]["error_body_status"] == "declared_empty",
        str(e.get("err")))
    e = g("err_partial_timeout"); add("err_partial_timeout",
        e.get("statuses") == ["http_error"] and e["err"][0]["error_body_status"] == "read_timeout_partial"
        and e["err"][0]["error_body_bytes_kept"] == 40 and 1.5 < e.get("duration_s", 0) < 4.5,
        f"capture={e.get('err', [{}])[0].get('error_body_status')} dur={e.get('duration_s')}")
    e = g("err_over_cap"); add("err_over_cap",
        e.get("statuses") == ["http_error"] and e["err"][0]["error_body_status"] == "truncated_over_cap"
        and e["err"][0]["error_body_bytes_kept"] == 65536
        and e["err"][0]["error_body_declared_len"] > 200000, str(e.get("err")))
    e = g("err_close_delim"); add("err_close_delim",
        e.get("statuses") == ["http_error"] and e["err"][0]["error_body_status"] == "complete"
        and e["err"][0]["error_body_framing"] == "close_delimited"
        and e["err"][0]["error_body_bytes_kept"] == 13, str(e.get("err")))
    e = g("c2_19_no_window"); add("c2_19_no_window",
        e.get("statuses", []).count("completed") == 16 and e.get("statuses", []).count("http_error") == 3
        and not e.get("stop_event"), f"statuses={e.get('statuses')}")
    e = g("c2_20_scattered"); se = e.get("stop_event", {}); ev = se.get("evidence", {})
    add("c2_20_scattered", se.get("reason") == "c2_fail_streak_or_window" and se.get("sent") == 20
        and ev.get("last20_len") == 20 and ev.get("last20_terminals_fails") == 5
        and ev.get("fail_streak") == 1,
        f"WINDOW rule: len={ev.get('last20_len')} fails={ev.get('last20_terminals_fails')} "
        f"streak={ev.get('fail_streak')} sent={se.get('sent')}")
    e = g("c2_slide_out"); add("c2_slide_out",
        len(e.get("statuses", [])) == 24 and not e.get("stop_event"),
        f"n={len(e.get('statuses', []))} stop={e.get('stop_event', {}).get('reason')}")
    e = g("c2_streak"); se = e.get("stop_event", {})
    add("c2_streak", se.get("reason") == "c2_fail_streak_or_window"
        and se.get("evidence", {}).get("fail_streak") == 5 and se.get("sent") == 8,
        f"stop={se.get('reason')} sent={se.get('sent')} ev={se.get('evidence')}")
    e = g("c2_streak_reset"); add("c2_streak_reset",
        len(e.get("statuses", [])) == 10 and not e.get("stop_event")
        and e.get("run_final_state", {}).get("fail_streak") == 0,
        f"n={len(e.get('statuses', []))} stop={e.get('stop_event', {}).get('reason')}")
    e = g("heartbeat_only"); add("heartbeat_only",
        e.get("statuses") == ["timeout"] and e.get("timeout_kinds") == ["first_output_timeout"]
        and 1.5 < e.get("duration_s", 0) < 4.5,
        f"kind={e.get('timeout_kinds')} dur={e.get('duration_s')} (bytes flowed but no gen)")
    e = g("headers_silent"); add("headers_silent",
        e.get("statuses") == ["timeout"] and e.get("timeout_kinds") == ["first_output_timeout"],
        f"kind={e.get('timeout_kinds')} (headers must NOT cancel first-gen deadline)")
    e = g("upload_stall"); add("upload_stall",
        e.get("statuses") == ["timeout"] and e.get("timeout_kinds") == ["total_timeout"]
        and (e.get("r0", {}) or {}).get("detail") == "upload_stall" and e.get("duration_s", 0) > 6,
        f"kind={e.get('timeout_kinds')} detail={(e.get('r0', {}) or {}).get('detail')} dur={e.get('duration_s')}")
    e = g("conn_reset"); add("conn_reset",
        e.get("statuses") == ["transport_error"] and "read" in ((e.get("r0", {}) or {}).get("error") or ""),
        f"status={e.get('statuses')} err={(e.get('r0', {}) or {}).get('error')}")
    e = g("mid_idle"); add("mid_idle",
        e.get("statuses") == ["timeout"] and e.get("timeout_kinds") == ["read_idle_timeout"],
        f"kind={e.get('timeout_kinds')}")
    e = g("drip_total"); add("drip_total",
        e.get("statuses") == ["timeout"] and e.get("timeout_kinds") == ["total_timeout"],
        f"kind={e.get('timeout_kinds')} (drips must NOT classify as idle)")
    e = g("normal"); r0 = e.get("r0", {})
    add("normal", e.get("statuses") == ["completed"]
        and r0.get("t_first_gen_type") == "content" and r0.get("t_usage_ms") is not None
        and r0.get("t_done_ms") is not None and r0.get("t_usage_ms") <= r0.get("t_done_ms")
        and r0.get("usage_final", {}).get("prompt_tokens_details", {}).get("cached_tokens") == 40,
        f"usage@{r0.get('t_usage_ms')} done@{r0.get('t_done_ms')}")
    e = g("usage_missing"); add("usage_missing",
        e.get("statuses") == ["completed"] and (e.get("r0", {}) or {}).get("usage_final") is None
        and e.get("run_final_state", {}).get("usage_pair_bad") == 1,
        f"completed w/o usage, pair_bad={e.get('run_final_state', {}).get('usage_pair_bad')}")
    e = g("eof_no_done"); add("eof_no_done",
        e.get("statuses") == ["stream_incomplete"], str(e.get("statuses")))
    e = g("c3_then_drain_cancel"); se = e.get("stop_event", {})
    add("c3_then_drain_cancel", se.get("reason") == "c3_public_error"
        and sorted(e.get("statuses", [])) == ["api_error", "cancelled"]
        and e.get("run_final_state", {}).get("term_fail") == 1
        and e.get("duration_s", 0) < 8,
        f"stop={se.get('reason')} statuses={e.get('statuses')} dur={e.get('duration_s')} "
        f"(cancelled excluded from window)")
    e = g("lifecycle"); fin = e.get("run_final_state", {}); prog = e.get("progress", {})
    dd = prog.get("drain_deadline_rel_s")
    add("lifecycle", e.get("statuses") == ["completed"] * 3 and fin.get("stop_reason") is None
        and e.get("terminal_seq") == [1, 2, 3]
        and isinstance(dd, (int, float)) and 0 < dd < 100000
        and e.get("ledger", {}).get("n") == 3 and e.get("ledger", {}).get("sent_true") == 3,
        f"stop={fin.get('stop_reason')} seq={e.get('terminal_seq')} drain_dd={dd} ledger={e.get('ledger')}")
    e = g("c1_late"); se = e.get("stop_event", {})
    add("c1_late", se.get("reason") == "c1_late_gt5s" and se.get("sent") == 0,
        f"stop={se.get('reason')} sent={se.get('sent')}")
    e = g("c1_cap"); se = e.get("stop_event", {})
    add("c1_cap", se.get("reason") == "c1_inflight_cap" and se.get("sent") == 1,
        f"stop={se.get('reason')} sent={se.get('sent')} statuses={e.get('statuses')}")
    return V

async def amain():
    os.environ["P3_TEST_MODE"] = "1"; os.environ["AIGW_API_KEY"] = "acceptance-no-secret"
    os.environ["P3_URL"] = "[http://127.0.0.1](http://127.0.0.1):1/v1/chat/completions"   # loopback at import-time check
    import replay_client_v2 as rc
    for name, n, seq, patch in CASES:
        await run_case(rc, name, n, seq, patch)
    V = verdicts()
    npass = sum(1 for v in V if v["pass"])
    print("\n=== P3-4 acceptance (offline, loopback, TEST timeouts) ===")
    for v in V:
        print(f"{'PASS' if v['pass'] else 'FAIL'}  {v['case']:<22} {v['note']}")
    print(f"--- {npass}/{len(V)} pass ---")
    json.dump({"verdicts": V, "results": RESULTS},
              open(os.path.join(ROOT, "acceptance_out.json"), "w"), indent=1, ensure_ascii=False)

if __name__ == "__main__":
    asyncio.run(amain())
```


#### `analyze_p3_4.py`

```python
#!/usr/bin/env python3.13
"""P3-4 §5.2 conditional analysis over the round-1 (P3-3) artifacts — offline,
no network. Reads originals read-only; writes analysis_p3_4_out.json and
per_request_table.tsv in THIS directory (p3-4), never into the p3-3 run dir.

Sections:
  1 per-request table (all 154 sent rows + structural body fields, lazy-read)
  2 similar-P -> (U vs TTFT) and similar-U -> (inflight vs TTFT), Spearman
    with permutation p-values, bins stated with n and boundaries
  3 prefix families (message-prefix hashes; content never leaves this box —
    only hashes/counts/timelines in outputs)
  4 the 20 HTTP-400 failures vs size-matched completed structural comparison
  5 historical-baseline availability statement from dataset_manifest.json
"""
import json, os, hashlib, statistics, random
from collections import Counter, defaultdict

P3 = "/mnt/esfs/zhangxiyue/DSK_11.15/artifacts/maas_pilot/p3-3-20261115T113800Z"
HERE = os.path.dirname(os.path.abspath(__file__))

rows = [json.loads(l) for l in open(os.path.join(P3, "results.jsonl"))]
plan = {json.loads(l)["record_id"]: json.loads(l)
        for l in open(os.path.join(P3, "selected_requests.jsonl"))}
REQFD = open(os.path.join(P3, "data", "requests.jsonl"), "rb")
manifest = json.load(open(os.path.join(P3, "data", "dataset_manifest.json")))

# run-relative times (reverify method: never sort events.jsonl directly)
for r in rows:
    r["_disp"] = plan[r["record_id"]]["offset_s"] + r["dispatch_dev_ms"] / 1000.0
    r["_term"] = r["_disp"] + r["t_close_ms"] / 1000.0
rows.sort(key=lambda r: r["_term"])

# inflight at each dispatch (alive intervals)
for r in rows:
    r["_infl_at_disp"] = sum(1 for q in rows if q is not r and q["_disp"] <= r["_disp"] < q["_term"])

# ---- 1. per-request table with body structure --------------------------------
def body_struct(rec):
    REQFD.seek(rec["req_offset"]); raw = REQFD.read(rec["req_len"])
    b = json.loads(raw)["request_body"]
    msgs = b.get("messages") or []
    roles = Counter(m.get("role") for m in msgs)
    std_top = {"model", "messages", "stream", "stream_options", "tools", "tool_choice",
               "temperature", "top_p", "max_tokens", "max_completion_tokens", "n",
               "stop", "presence_penalty", "frequency_penalty", "user", "logprobs",
               "top_logprobs", "seed", "response_format", "request_id"}
    return {
        "max_tokens": b.get("max_tokens"), "max_completion_tokens": b.get("max_completion_tokens"),
        "n_messages": len(msgs), "roles": dict(roles),
        "has_tools": bool(b.get("tools")), "n_tools": len(b.get("tools") or []),
        "tool_choice": b.get("tool_choice"),
        "nonstd_top_keys": sorted(set(b) - std_top),
        "src_model": b.get("model"),
    }

for r in rows:
    r["_b"] = body_struct(plan[r["record_id"]])
    r["_b"]["req_bytes"] = r["req_bytes"]           # actual sent bytes from results row

TSV_COLS = ["terminal_seq", "record_id", "ab", "phase", "status", "http_status",
            "spec_alias", "src_model", "req_bytes", "n_messages", "roles",
            "has_tools", "n_tools", "max_tokens", "max_completion_tokens",
            "nonstd_top_keys", "planned_offset_s", "dispatch_dev_ms", "inflight_at_dispatch",
            "t_first_byte_ms", "t_first_gen_ms", "t_done_ms", "t_close_ms",
            "prompt_tokens", "cached_tokens", "uncached_U", "cache_ratio_CP",
            "completion_tokens", "finish_reason", "error_body_status"]
with open(os.path.join(HERE, "per_request_table.tsv"), "w") as f:
    f.write("\t".join(TSV_COLS) + "\n")
    for r in rows:
        u = r.get("usage_final") or {}
        P = u.get("prompt_tokens"); C = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
        f.write("\t".join(str(x) for x in [
            r.get("terminal_seq"), r["record_id"], r["ab"], r["phase"], r["status"],
            r.get("http_status"), r.get("spec_alias"), r["_b"]["src_model"], r["req_bytes"],
            r["_b"]["n_messages"], json.dumps(r["_b"]["roles"], ensure_ascii=False),
            r["_b"]["has_tools"], r["_b"]["n_tools"], r["_b"]["max_tokens"],
            r["_b"]["max_completion_tokens"], ",".join(r["_b"]["nonstd_top_keys"]) or "-",
            plan[r["record_id"]]["offset_s"], r["dispatch_dev_ms"], r["_infl_at_disp"],
            r.get("t_first_byte_ms"), r.get("t_first_gen_ms"), r.get("t_done_ms"),
            r.get("t_close_ms"), P, C,
            (P - C) if isinstance(P, int) and isinstance(C, int) else None,
            round(C / P, 4) if isinstance(P, int) and P and isinstance(C, int) else None,
            u.get("completion_tokens"), r.get("finish_reason"), r.get("error_body_status"),
        ]) + "\n")

# ---- 2. conditional correlations ----------------------------------------------
def spearman(x, y):
    if len(x) < 3: return None
    def rank(v):
        s = sorted(range(len(v)), key=lambda i: v[i])
        rk = [0.0] * len(v); i = 0
        while i < len(s):
            j = i
            while j + 1 < len(s) and v[s[j + 1]] == v[s[i]]: j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1): rk[s[k]] = avg
            i = j + 1
        return rk
    rx, ry = rank(x), rank(y)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else None

def perm_p(x, y, rho, n=2000, seed=7):
    if rho is None or len(x) < 4: return None
    rnd = random.Random(seed); hits = 0
    for _ in range(n):
        y2 = y[:]; rnd.shuffle(y2)
        r2 = spearman(x, y2)
        if r2 is not None and abs(r2) >= abs(rho): hits += 1
    return round((hits + 1) / (n + 1), 4)

ok = [r for r in rows if r["status"] == "completed"]
for r in ok:
    u = r["usage_final"]
    r["_P"] = u["prompt_tokens"]; r["_C"] = u["prompt_tokens_details"]["cached_tokens"]
    r["_U"] = r["_P"] - r["_C"]; r["_ttft"] = r["t_first_gen_ms"]

P_BINS = [(0, 10000), (10000, 30000), (30000, 60000), (60000, 10**9)]
U_BINS = [(0, 10000), (10000, 30000), (30000, 10**9)]
def binres(bins, key, dep, label):
    out = []
    for lo, hi in bins:
        g = [r for r in ok if lo <= r[key] < hi]
        if len(g) < 3:
            out.append({"bin": [lo, hi], "n": len(g), "rho": None, "p": None,
                        "note": "n<3 no correlation computed"}); continue
        x = [r[key] for r in g]; y = [r[dep] for r in g]
        rho = spearman(x, y)
        out.append({"bin": [lo, hi], "n": len(g), "rho": round(rho, 3) if rho is not None else None,
                    "p_perm": perm_p(x, y, rho),
                    "x_range": [min(x), max(x)], "y_P50_P90_ms": [
                        round(statistics.median(y), 0), round(sorted(y)[int(0.9 * (len(y) - 1))], 0)]})
    return {"question": label, "bins": out}

corr = {
    "similarP_U_vs_TTFT": binres(P_BINS, "_P", "_ttft",
        "holding prompt size P similar, does more uncached U lengthen TTFT?"),
    "similarU_inflight_vs_TTFT": binres(U_BINS, "_U", "_infl_at_disp",
        "holding uncached U similar, does inflight concurrency lengthen TTFT?"),
    "overall_U_vs_TTFT": {"n": len(ok), "rho": round(spearman([r["_U"] for r in ok], [r["_ttft"] for r in ok]), 3),
                          "p_perm": perm_p([r["_U"] for r in ok], [r["_ttft"] for r in ok], spearman([r["_U"] for r in ok], [r["_ttft"] for r in ok]))},
    "overall_P_vs_TTFT": {"n": len(ok), "rho": round(spearman([r["_P"] for r in ok], [r["_ttft"] for r in ok]), 3)},
    "overall_inflight_vs_TTFT": {"n": len(ok), "rho": round(spearman([r["_infl_at_disp"] for r in ok], [r["_ttft"] for r in ok]), 3)},
    "cp_vs_ttft": {"n": len(ok), "rho": round(spearman([r["_C"] / r["_P"] for r in ok], [r["_ttft"] for r in ok]), 3),
                   "note": "cache ratio vs TTFT across all completed"},
}

# ---- 3. prefix families --------------------------------------------------------
def prefix_key(rec):
    REQFD.seek(rec["req_offset"]); b = json.loads(REQFD.read(rec["req_len"]))["request_body"]
    msgs = b.get("messages") or []
    pre = json.dumps(msgs[:2], ensure_ascii=False, sort_keys=True)   # first 2 messages
    return hashlib.sha256(pre.encode()).hexdigest()[:16]

fam = defaultdict(list)
for r in rows:
    fam[(r["appid"], prefix_key(plan[r["record_id"]]))].append(r)
fam_out = []
for (appid, hk), members in fam.items():
    if len(members) < 2: continue
    members.sort(key=lambda r: r["_disp"])
    tl = []
    for i, r in enumerate(members):
        u = r.get("usage_final") or {}
        P = u.get("prompt_tokens"); C = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
        tl.append({"seq": i, "rid": r["record_id"][-10:], "ab": r["ab"], "disp_s": round(r["_disp"], 1),
                   "status": r["status"],
                   "gap_from_prev_s": round(r["_disp"] - members[i - 1]["_disp"], 1) if i else None,
                   "P": P, "C": C, "CP": round(C / P, 3) if isinstance(P, int) and P and isinstance(C, int) else None,
                   "ttft_ms": r.get("t_first_gen_ms"),
                   "prior_family_terminal_before_disp": (
                       members[i - 1]["_term"] <= r["_disp"]) if i else None})
    comp = [t for t in tl if t["status"] == "completed"]
    fam_out.append({"appid_tail": appid[-6:], "prefix_hash": hk, "n_members": len(members),
                    "timeline": tl,
                    "first_vs_later_CP": ([comp[0]["CP"]] + [t["CP"] for t in comp[1:]]) if comp else [],
                    "first_vs_later_ttft_ms": ([comp[0]["ttft_ms"]] + [t["ttft_ms"] for t in comp[1:]]) if comp else []})
fam_out.sort(key=lambda f: -f["n_members"])
fam_summary = {
    "requests_in_families_ge2": sum(f["n_members"] for f in fam_out),
    "families_ge2": len(fam_out),
    "largest_family_n": fam_out[0]["n_members"] if fam_out else 0,
    "descriptive_pattern": None,
}
# descriptive: later members vs first member (cache ratio up? ttft down?)
if fam_out:
    cps, tts = [], []
    for f in fam_out:
        c = [t for t in f["timeline"] if t["status"] == "completed" and t["CP"] is not None]
        if len(c) >= 2:
            cps.append((c[0]["CP"], statistics.mean([t["CP"] for t in c[1:]])))
            tts.append((c[0]["ttft_ms"], statistics.mean([t["ttft_ms"] for t in c[1:]])))
    if cps:
        fam_summary["descriptive_pattern"] = {
            "families_with_ge2_completed": len(cps),
            "first_member_CP_mean": round(statistics.mean(a for a, _ in cps), 3),
            "later_member_CP_mean": round(statistics.mean(b for _, b in cps), 3),
            "first_member_ttft_ms_mean": round(statistics.mean(a for a, _ in tts), 0),
            "later_member_ttft_ms_mean": round(statistics.mean(b for _, b in tts), 0),
            "note": "descriptive only, n small; later members reuse warm prefix",
        }

# ---- 4. failures vs size-matched completed ------------------------------------
bad = [r for r in rows if r["status"] == "http_error"]
bad_bytes = [r["req_bytes"] for r in bad]
lo, hi = min(bad_bytes), max(bad_bytes)
match = [r for r in ok if lo <= r["req_bytes"] <= hi]
def struct_summary(group):
    return {
        "n": len(group),
        "req_bytes_min_med_max": [min(r["req_bytes"] for r in group),
                                  int(statistics.median([r["req_bytes"] for r in group])),
                                  max(r["req_bytes"] for r in group)],
        "spec_alias": dict(Counter(r.get("spec_alias") for r in group)),
        "ab": dict(Counter(r["ab"] for r in group)),
        "src_model": dict(Counter(r["_b"]["src_model"] for r in group)),
        "max_tokens_present": sum(1 for r in group if r["_b"]["max_tokens"] is not None),
        "max_completion_tokens_present": sum(1 for r in group if r["_b"]["max_completion_tokens"] is not None),
        "max_tokens_values": dict(Counter(r["_b"]["max_tokens"] for r in group if r["_b"]["max_tokens"] is not None)),
        "has_tools": sum(1 for r in group if r["_b"]["has_tools"]),
        "n_messages_min_med_max": [min(r["_b"]["n_messages"] for r in group),
                                   int(statistics.median([r["_b"]["n_messages"] for r in group])),
                                   max(r["_b"]["n_messages"] for r in group)],
        "role_tool_present": sum(1 for r in group if r["_b"]["roles"].get("tool")),
        "role_system_present": sum(1 for r in group if r["_b"]["roles"].get("system")),
        "nonstd_keys": dict(Counter(k for r in group for k in r["_b"]["nonstd_top_keys"])),
        "prompt_tokens_min_med_max": (
            [min(r["_P"] for r in group), int(statistics.median([r["_P"] for r in group])),
             max(r["_P"] for r in group)]
            if any("_P" in r for r in group) else None),   # failures carry no usage
    }
fail_cmp = {
    "failures_n20": struct_summary(bad),
    "completed_in_same_byte_range": struct_summary(match),
    "byte_range": [lo, hi],
    "completed_prompt_tokens_overall_max": max(r["_P"] for r in ok),
    "smallest_failure_req_bytes": lo,
    "n_completed_ge_smallest_failure_bytes": len(match),
    "max_prompt_tokens_among_size_matched_completed": max((r["_P"] for r in match), default=None),
    "finding": None,
}
if match:
    fail_cmp["finding"] = (
        "size-matched completed exist up to %d bytes vs smallest failure %d bytes; bytes do not "
        "separate the groups — token-level (prompt_tokens) does: completed max %s overall "
        "(%s within byte range) vs failures rejected before any token count" % (
            max(r["req_bytes"] for r in match), lo,
            fail_cmp["completed_prompt_tokens_overall_max"],
            fail_cmp["max_prompt_tokens_among_size_matched_completed"]))

# ---- 5. historical baseline availability ---------------------------------------
ls = manifest.get("length_stats") or {}
avail = {
    "completion_tokens_historical": {ab: v.get("completion_tokens_historical")
                                     for ab, v in ls.items()
                                     if isinstance(v, dict) and "completion_tokens_historical" in v},
    "historical_cached_tokens_fields": "ABSENT in dataset_manifest.json",
    "historical_ttft_fields": "ABSENT in dataset_manifest.json",
    "statement": "No comparable historical per-request cached_tokens or TTFT exists in the "
                 "manifest; only completion_tokens stats. Therefore no cache/TTFT improvement "
                 "percentage vs history can be stated — replay-internal comparisons only.",
}

out = {"n_rows": len(rows), "correlations": corr, "prefix_families": fam_summary,
       "families_detail_top8": fam_out[:8], "failures_vs_matched": fail_cmp,
       "historical_baseline_availability": avail,
       "ttft_ms_by_ab": {ab: {"n": len([r for r in ok if r["ab"] == ab]),
                              "P50": round(statistics.median([r["_ttft"] for r in ok if r["ab"] == ab]), 0)}
                         for ab in ("A", "B")}}
json.dump(out, open(os.path.join(HERE, "analysis_p3_4_out.json"), "w"), indent=1, ensure_ascii=False)
print(json.dumps({k: v for k, v in out.items() if k != "families_detail_top8"},
                 indent=1, ensure_ascii=False))
print("\n-- top prefix families --")
for f in fam_out[:8]:
    print(f["n_members"], f["appid_tail"], f["prefix_hash"],
          [(t["seq"], t["status"][:4], t["CP"], t["ttft_ms"]) for t in f["timeline"]][:8])
```

#### `diag_call.py`

```
#!/usr/bin/env python3.13
"""P3-4 §6 online diagnosis — serial one-shot calls, budget-capped.

Reuses replay_client_v2.send_request (the repaired request path) directly; the
2,911-request scheduler is NOT started. Diagnosis results are kept separate
from round-1 data (own diag/ dir; never merged into p3-3 artifacts).

Usage: diag_call.py <tag> <record_id> [key=value ...]
  e.g. diag_call.py c1_verbatim p3-1-5600c009ee10505d-L100
       diag_call.py c2_cap32k   p3-1-5600c009ee10505d-L100 max_tokens=32000

Hard budget enforced here: MAX_CALLS=6 total across the whole diagnosis
(counter file diag/_budget.json), concurrency 1, single call, wall clock
60 min. Stops are manual between calls (no auto-retry, no follow-on calls).

Auth: AIGW_API_KEY environment variable only (injected by the approved
os.execve wrapper); never written to disk/logs/output.
"""
import asyncio, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
P3 = "/mnt/esfs/zhangxiyue/DSK_11.15/artifacts/maas_pilot/p3-3-20261115T113800Z"
DIAG = os.path.join(HERE, "diag")
os.makedirs(DIAG, exist_ok=True)
MAX_CALLS, WALL_S = 6, 3600.0
STOP_STATUSES = (401, 403, 429)  # plus any 5xx -> halt further calls (manual)

def budget():
    p = os.path.join(DIAG, "_budget.json")
    b = json.load(open(p)) if os.path.exists(p) else {"calls_used": 0, "wall_start": None}
    return b, p

def main():
    tag, rid = sys.argv[1], sys.argv[2]
    muts = dict(a.split("=", 1) for a in sys.argv[3:])
    b, bp = budget()
    if b["calls_used"] >= MAX_CALLS:
        sys.exit(f"budget exhausted: {b['calls_used']}/{MAX_CALLS} calls used — stopping")
    if b["wall_start"] is None:
        b["wall_start"] = time.time()
    if time.time() - b["wall_start"] > WALL_S:
        sys.exit("60-min diagnosis wall clock exceeded — stopping")
    b["calls_used"] += 1              # count at dispatch: success/failure/timeout all count
    b["last_call"] = {"tag": tag, "record_id": rid,
                      "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    json.dump(b, open(bp, "w"), indent=1)
    plan = {json.loads(l)["record_id"]: json.loads(l)
            for l in open(os.path.join(P3, "selected_requests.jsonl"))}
    if rid not in plan:
        sys.exit(f"record {rid} not in plan")
    rec = plan[rid]

    fd = open(os.path.join(P3, "data", "requests.jsonl"), "rb")
    fd.seek(rec["req_offset"])
    src = json.loads(fd.read(rec["req_len"]))["request_body"]

    # adaptations: model target always; stream/include_usage only as-needed
    body = dict(src)
    body["model"] = "DeepSeek-V4-Flash"
    body["stream"] = True
    body.setdefault("stream_options", {})["include_usage"] = True
    mut_log = {}
    for k, v in muts.items():
        old = body.get(k, "<absent>")
        try: v = int(v)
        except ValueError:
            try: v = float(v)
            except ValueError: pass
        body[k] = v
        mut_log[k] = {"original": old, "set_to": v}
    adapted = {"model": True, "stream": True, "stream_options.include_usage": True,
               **{k: v["set_to"] for k, v in mut_log.items()}}

    sys.path.insert(0, HERE)
    os.environ["P3_TEST_MODE"] = "0"   # real timeouts for online diagnosis
    import replay_client_v2 as rc2
    rc2.API_KEY = os.environ.get("AIGW_API_KEY", "")
    if not rc2.API_KEY:
        sys.exit("AIGW_API_KEY not set — refusing to run (no auth bypass)")
    rc2.P3_DIR = DIAG
    rc2.T0 = time.monotonic()
    rc2.S = {"run_id": "p3-4-diag-" + tag, "last20": []}
    rc2.F_EVT = open(os.path.join(DIAG, "diag_events.jsonl"), "a", buffering=1)

    st = {"run_id": rc2.S["run_id"], "record_id": rid, "tag": tag, "ab": "A",
          "adaptations": adapted, "mutations": mut_log,
          "planned_offset_s": rec["offset_s"],
          "events": 0, "content_chars": 0, "reasoning_chars": 0, "tool_calls": 0,
          "src_model": src.get("model")}
    t = time.monotonic()
    asyncio.run(rc2.send_request(rec, body, st))
    st["wall_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    # redaction: keep structural summary of error body, full body only in raw bin
    eb = st.get("error_body")
    if eb is not None:
        open(os.path.join(DIAG, f"{tag}_error_body.bin"), "w",
             encoding="utf-8", errors="replace").write(eb)
        st["error_body_redacted"] = eb[:400]          # message-type text, lengths only in report
    st.pop("error_body", None)
    st.pop("resp_headers", None)                      # ids kept separately below
    json.dump(st, open(os.path.join(DIAG, f"{tag}.json"), "w"), indent=1, ensure_ascii=False)

    b["last_call"] = {"tag": tag, "record_id": rid, "status": st.get("status"),
                      "http_status": st.get("http_status"), "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    b["elapsed_wall_s"] = round(time.time() - b["wall_start"], 1)
    json.dump(b, open(bp, "w"), indent=1)

    keep = {k: st.get(k) for k in ("tag", "status", "http_status", "error_body_status",
                                   "error_body_redacted", "x_ma_request_id", "x_instance_group",
                                   "req_bytes", "t_first_byte_ms", "t_first_gen_ms",
                                   "t_done_ms", "t_close_ms", "finish_reason", "usage_final",
                                   "x_gateway_trace")}
    print(json.dumps(keep, ensure_ascii=False, indent=1))
    if st.get("http_status") in STOP_STATUSES or (st.get("http_status") or 0) >= 500:
        print(f"!! stop-condition http_status={st.get('http_status')} — do NOT issue further calls", file=sys.stderr)

if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main()
```

## 9. 自检

- 一份自包含Markdown，含结论/核验/修复/验收/复核/勘误/分析/诊断/五问/命令/源码
- 未跑第二轮两小时；未启动2911调度器；诊断2/6次、并发1、无重试、28.6s≪60min
- 无凭证、无业务正文、无生成正文、无个人信息（错误正文为网关元数据）
- 原始12文件未动（SHA重验一致）；诊断数据独立于首轮数据
- 无"较原MaaS改善%"类无基线结论；估算处均已标注口径
- 勘误表完整（旧报告3处更正+2处确认+本轮用例迭代披露）